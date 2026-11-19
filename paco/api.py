"""Local forecast service. HTTP exposes read-only projections of the private warehouse."""
from contextlib import asynccontextmanager
import base64
import hmac
import os
from typing import Literal
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import psycopg
from psycopg_pool import PoolTimeout
from .db import one, rows, pool
from .paths import ROOT

@asynccontextmanager
async def lifespan(app):
    app.state.pool = pool()
    app.state.pool.open(wait=True)
    try:
        yield
    finally:
        app.state.pool.close()

app = FastAPI(title="Paco Preds",version="1.0.0",lifespan=lifespan,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","[::1]","testserver"])

@app.middleware("http")
async def headers(request, call_next):
    password=os.environ.get("PACO_WEB_PASSWORD")
    if password:
        expected="Basic "+base64.b64encode(("paco:"+password).encode()).decode()
        if not hmac.compare_digest(request.headers.get("Authorization","").encode(),expected.encode()):
            return JSONResponse({"detail":"Sign in to the local workspace"},401,headers={"WWW-Authenticate":'Basic realm="Paco Preds"'})
    response = await call_next(request)
    response.headers.update({"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'","Cache-Control":"no-cache"})
    return response

@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def database_busy(request, exc):
    return JSONResponse({"detail":"Database unavailable. Check the local service log and retry."}, status_code=503)

def connection():
    return app.state.pool.connection()

def relation(conn, name):
    return one(conn, "select to_regclass(%s) is not null as present",(name,))["present"]

def catalog(conn):
    return "paco_feed.effective_fixtures" if relation(conn,"paco_feed.effective_fixtures") else "paco.catalog"

def current_evaluation(conn):
    result = one(conn,"select evaluation from paco.model_runs where active")
    return result["evaluation"] if result else {}

def last_ingest(conn):
    if relation(conn, "paco_feed.run"):
        rec = one(conn,"select to_jsonb(r) as data from paco_feed.run r where r.finished_at is not null order by r.run_id desc limit 1")
        if rec:
            item=rec["data"]
            return {"source":item.get("provider") or item.get("source") or "Scheduled feeds","status":item.get("status"),"at":item.get("finished_at") or item.get("started_at"),"details":item}
    return one(conn,"select 'Historical release' as source,'restored' as status,max(created_at) as at from operations.dataset_releases")

@app.get("/api/health")
def health():
    with connection() as c:
        return {"status":"ok","database":one(c,"select current_database() as db")["db"],"model_ready":bool(one(c,"select 1 from paco.model_runs where active"))}

@app.get("/api/overview")
def overview():
    with connection() as c:
        table=catalog(c)
        groups=rows(c,f"""select competition,count(*) as fixtures,count(*) filter(where status='completed') as completed,
                     count(*) filter(where status='scheduled') as scheduled from {table} group by competition order by fixtures desc,competition""")
        seasons=rows(c,f"select distinct season from {table} order by season desc")
        last=last_ingest(c)
        featured=one(c,f"""select fixture_id from {table} where status='scheduled' and local_match_date>=current_date
             order by local_match_date,kickoff_utc nulls last,fixture_id limit 1""")
        release=one(c,"select max(created_at) as at from operations.dataset_releases")
        totals={k:sum(item[k] for item in groups) for k in ("fixtures","completed","scheduled")}
        return {"as_of":last["at"] or release["at"],"release_at":release["at"],"totals":dict(totals,competitions=len(groups)),
                "competitions":[dict(g,name=g["competition"]) for g in groups],"seasons":[s["season"] for s in seasons],
                "latest_ingest":last,"featured_fixture_id":featured["fixture_id"] if featured else None}

@app.get("/api/fixtures")
def fixtures(status:Literal["all","scheduled","completed","postponed","cancelled"]="scheduled",
             competition:str=Query("",max_length=120),season:str=Query("",max_length=12),
             q:str=Query("",max_length=120),page:int=Query(1,ge=1,le=100000),page_size:int=Query(12,ge=1,le=100)):
    parts=[]
    args=[]
    for col, val in (("status",status if status!="all" else ""),("competition",competition),("season",season)):
        if val:
            parts.append(f"{col}=%s")
            args.append(val)
    if q.strip():
        parts.append("(strpos(lower(home_team),lower(%s))>0 or strpos(lower(away_team),lower(%s))>0)")
        args += [q.strip(),q.strip()]
    where=" where "+" and ".join(parts) if parts else ""
    order="local_match_date desc nulls last,kickoff_utc desc nulls last,fixture_id" if status in ("completed","all") else "case when local_match_date>=current_date then 0 else 1 end,local_match_date nulls last,kickoff_utc nulls last,fixture_id"
    with connection() as c:
        table=catalog(c)
        total=one(c,f"select count(*) as n from {table}{where}",args)["n"]
        items=rows(c,f"select * from {table}{where} order by {order} limit %s offset %s",[*args,page_size,(page-1)*page_size])
        return {"items":items,"total":total,"page":page,"page_size":page_size}

def historical_forecasts(c, fixture_id):
    return rows(c,"""select m.market_code as market, mv.model_name as model, f.generated_at as issued_at,
       sn.cutoff_at as cutoff,r.mode as scope, 'archive' as origin,
       jsonb_object_agg(s.selection_code, p.probability) as probabilities, f.expected_value as expected
       from predictions.forecasts f join predictions.inference_runs r using(inference_id)
       join operations.model_versions mv using(model_id) join features.snapshots sn using(snapshot_id)
       join market_data.contracts k on k.contract_id=f.contract_id join market_data.market_definitions m using(definition_id)
       join predictions.selection_probabilities p using(forecast_id) join market_data.selections s on s.selection_id=p.selection_id
       where f.fixture_id=%s and p.result_code='win' group by f.forecast_id,m.market_code,mv.model_name,sn.cutoff_at,r.mode
       order by f.forecast_id""",(fixture_id,))

def team_stats(c,fid):
    data=rows(c,"""select distinct on (side) side,team_id,shots_for,shots_on_target,corners,yellows,reds,xg
                    from analytics.team_match_facts where fixture_id=%s order by side,build_id desc""",(fid,))
    sides={row["side"]:row for row in data}
    result={}
    labels={"shots_for":"Shots","shots_on_target":"Shots on target","corners":"Corners","yellows":"Yellow cards","reds":"Red cards","xg":"Expected goals"}
    for col,label in labels.items():
        v={s:sides.get(s,{}).get(col) for s in ("home","away")}
        if any(value is not None for value in v.values()):
            result[label]={"label":label,**v}
    if relation(c,"paco_feed.team_stats"):
        extra=rows(c,"select * from paco_feed.team_stats where fixture_id=%s",(fid,))
        live_labels={**labels,"shots":"Shots","yellow":"Yellow cards","red":"Red cards","yellow_cards":"Yellow cards","red_cards":"Red cards","on_target":"Shots on target"}
        for v in extra:
            label=live_labels.get(v["stat_code"],v["stat_code"].replace("_"," ").title())
            side=v.get("side")
            if side in ("home","away"):
                result.setdefault(label,{"label":label,"home":None,"away":None})[side]=v["value"]
    return list(result.values())

@app.get("/api/fixtures/{fixture_id}")
def detail(fixture_id:int):
    if not 0 < fixture_id < 2**63:
        raise HTTPException(404,"Unknown fixture")
    with connection() as c:
        obj=one(c,f"select * from {catalog(c)} where fixture_id=%s",(fixture_id,))
        if not obj:
            raise HTTPException(404,"Unknown fixture")
        # Preserve the latest pre-match issue per market and subject, including retired models.
        records=rows(c,"""select distinct on (f.market,f.subject_kind,f.subject_id) f.details,f.id
            from paco.forecast f join paco.model_runs r using(version)
            where f.fixture_id=%s and (r.active or (%s='completed' and f.details->>'mode'='pre_match'))
            order by f.market,f.subject_kind,f.subject_id,(f.details->>'mode'='pre_match') desc,
            f.issued_at desc,f.id desc""",(fixture_id,obj["status"]))
        forecasts=[dict(r["details"],forecast_id=r["id"]) for r in records]
        for item in forecasts:
            item["subject"]=item.get("subject_name")
            item["expected"]=item.get("mean")
            item["scope"]=item.get("scope") or item.get("mode")
        archived=historical_forecasts(c,fixture_id)
        if not forecasts:
            forecasts=archived
        players=rows(c,"""select p.player_id,p.full_name as name,t.team_name as team,f.started,f.minutes,f.shots,f.shots_on_target,f.goals
            from analytics.player_match_facts f join football_core.players p using(player_id) join football_core.teams t using(team_id)
            where f.fixture_id=%s order by t.team_name,p.full_name limit 100""",(fixture_id,))
        sources=rows(c,"""select distinct ds.display_name as name,d.source_url as url,d.retrieved_at as captured_at,d.sha256
            from match_data.fixture_source_ids m join operations.evidence e using(evidence_id)
            join operations.raw_documents d using(document_id) join operations.data_sources ds on ds.source_id=d.source_id where m.fixture_id=%s
            order by name,url""",(fixture_id,))
        score_source=one(c,"""select s.display_name as name,d.source_url as url,d.retrieved_at as captured_at,d.sha256
            from operations.evidence e join operations.raw_documents d using(document_id)
            join operations.data_sources s using(source_id) where e.evidence_id=%s""",(obj.get("score_evidence_id"),))
        if score_source and score_source not in sources:
            sources.append(score_source)
        if relation(c,"paco_feed.observation"):
            more=rows(c,"""select distinct o.source as name,r.url,r.fetched_at as captured_at,s.sha256 from paco_feed.observation o
                 join paco_feed.run r using(run_id) join paco_feed.snapshot s using(snapshot_id) where o.fixture_id=%s""",(fixture_id,))
            sources.extend(more)
        live_players=rows(c,"""select coalesce(p.full_name,x.player_name) as name,t.team_name as team,x.* from paco_feed.player_stats x
                  join football_core.teams t using(team_id) left join football_core.players p using(player_id) where x.fixture_id=%s""",(fixture_id,)) if relation(c,"paco_feed.player_stats") else []
        lineups=rows(c,"""select l.*,t.team_name as team from paco_feed.lineups l join football_core.teams t using(team_id) where fixture_id=%s""",(fixture_id,)) if relation(c,"paco_feed.lineups") else []
        odds=rows(c,"""select m.market_code as market,h.selection_code as selection,b.display_name as bookmaker,
                    h.decimal_odds,h.timing_label,h.quote_time from market_data.v_quote_history h
                    join market_data.market_definitions m using(definition_id) join market_data.bookmakers b using(bookmaker_id)
                    where h.fixture_id=%s order by b.display_name,m.market_code,h.timing_label,h.selection_code limit 120""",(fixture_id,))
        live_odds=rows(c,"""select * from paco_feed.observed_odds where fixture_id=%s
                  order by fetched_at desc,price_label limit 120""",(fixture_id,)) if relation(c,"paco_feed.observed_odds") else []
        settlements=rows(c,"""select distinct on(s.forecast_id) s.* from paco.settlement s join paco.forecast f on f.id=s.forecast_id
                    where f.fixture_id=%s order by s.forecast_id,s.settled_at desc,s.id desc""",(fixture_id,))
        marks={s["forecast_id"]:s for s in settlements}
        for f in forecasts:
            f["settlement"]=marks.get(f.get("forecast_id"))
        notes=[]
        if not forecasts:
            notes.append("No saved pre-match forecast for this fixture.")
        if not obj.get("kickoff_utc"):
            notes.append("The source records the local match date. Exact kickoff time is unknown.")
        if obj["status"]=="completed" and obj["home_goals_90"] is None:
            notes.append("Regulation score awaits verification.")
        return {"fixture":obj,"forecasts":forecasts,"archive_forecasts":archived,"statistics":team_stats(c,fixture_id),
                "players":players,"sources":sources,"notes":notes,"odds":odds,"live_player_observations":live_players,"lineups":lineups,"live_odds":live_odds}

@app.get("/api/models")
def models():
    with connection() as c:
        e=current_evaluation(c)
        items=[]
        for market in e.get("markets",[]):
            for family in market.get("models",[]):
                key=market.get("metric")
                test=family.get("test") or {}
                items.append({"market":market.get("label",market["code"]),"market_code":market["code"],"model":family["name"],
                    "metric":key,"value":test.get(key),"n":test.get("n",market.get("split",{}).get("test",0)),"selected":family["name"]==market.get("champion"),
                    "secondary_metrics":test,"validation":family.get("validation"),"split":market.get("split")})
        return {"items":items,"evaluation":e,"as_of":e.get("generated_at")}

@app.get("/api/coverage")
def coverage():
    with connection() as c:
        items=rows(c,"""select competition,season,fixtures,completed,scheduled,accepted_regulation_scores as scored,
                     player_shot_fixtures as player_shots, lineup_fixtures as lineups,odds_fixtures as odds,
                     completed_without_accepted_regulation_score as missing_scores from paco.edition_coverage order by competition,season desc""")
        sources=rows(c,"select display_name as name,base_url as url from operations.data_sources order by source_id")
        return {"items":items,"sources":sources,"as_of":one(c,"select max(created_at) as at from operations.dataset_releases")["at"],
                "notes":["Coverage counts describe the 18 November 2026 historical release. The fixture explorer also includes accepted feed updates.",
                         "Player shot coverage varies by provider and season. Unobserved counts stay unknown.",
                         "Betting odds in the historical release lack exact intraday quote times."]}

@app.get("/api/monitoring")
def monitoring():
    with connection() as c:
        feeds=rows(c,"""select distinct on(source,competition) source,competition,status,finished_at,applied,unchanged,quarantined
                     from paco_feed.run where finished_at is not null order by source,competition,run_id desc""")
        gaps=one(c,"select count(*) as open from paco_feed.quarantine where resolved_at is null")
        scores=rows(c,"""with recent as (select distinct on(forecast_id) * from paco.settlement
                 order by forecast_id,settled_at desc,id desc)
                 select f.market,count(*) as n,avg(s.log_loss) as log_loss,avg(s.absolute_error) as mae
                 from recent s join paco.forecast f on f.id=s.forecast_id
                 where f.details->>'mode'='pre_match' group by f.market order by f.market""")
        version=one(c,"select version,generated_at from paco.model_runs where active")
        return {"feeds":feeds,"unresolved_records":gaps["open"],"prospective_scores":scores,"active_model":version}

@app.get("/api/fixtures/{fixture_id}/history")
def issues(fixture_id:int,page:int=Query(1,ge=1,le=100000)):
    if not 0<fixture_id<2**63:
        raise HTTPException(404,"Unknown fixture")
    with connection() as c:
        if not one(c,f"select 1 from {catalog(c)} where fixture_id=%s",(fixture_id,)):
            raise HTTPException(404,"Unknown fixture")
        data=rows(c,"""select id,version,market,subject_kind,subject_id,issued_at,details from paco.forecast
                       where fixture_id=%s order by issued_at desc,id desc limit 100 offset %s""",(fixture_id,(page-1)*100))
        return {"items":data,"page":page,"page_size":100}

app.mount("/",StaticFiles(directory=ROOT / "web",html=True),name="website")
