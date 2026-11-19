"""Resolve canonical identities and atomically record provider revisions."""
from collections import defaultdict
from datetime import date
import unicodedata
from psycopg.types.json import Jsonb
from .feed_sources import InvalidRecord
from .paths import ROOT

CATALOG_FIELDS = ("fixture_id edition_id competition season local_match_date kickoff_utc stage matchday "
                  "home_team away_team venue status home_goals_90 away_goals_90 fixture_sources "
                  "fixture_source_families agreeing_score_source_families score_report_id score_evidence_id score_basis").split()

def norm(name):
    decomposed=unicodedata.normalize("NFKD",name.strip().casefold())
    return "".join(ch for ch in decomposed if ch.isalnum())

def init(conn):
    conn.execute((ROOT/"paco/feed.sql").read_text())

def one(conn,sql,args=()):
    row=conn.execute(sql,args).fetchone()
    return next(iter(row.values())) if row else None

class Edition:
    def __init__(self,conn,source,competition,year):
        self.db=conn
        self.competition=competition
        self.source=source
        self.season=f"{year}/{(year+1)%100:02d}"
        comp=one(conn,"SELECT competition_id FROM football_core.competitions WHERE competition_name=%s",(competition,))
        if comp is None: raise ValueError("unknown competition")
        season=one(conn,"SELECT season_id FROM football_core.seasons WHERE start_year=%s AND end_year=%s",(year,year+1))
        if season is None:
            season=one(conn,"INSERT INTO football_core.seasons (season_label,start_year,end_year) VALUES (%s,%s,%s) RETURNING season_id",(self.season,year,year+1))
        self.edition=one(conn,"SELECT competition_season_id FROM football_core.competition_seasons WHERE competition_id=%s AND season_id=%s",(comp,season))
        if self.edition is None:
            self.edition=one(conn,"INSERT INTO football_core.competition_seasons (competition_id,season_id,edition_label,status) VALUES (%s,%s,%s,'ongoing') RETURNING competition_season_id",(comp,season,competition+" "+self.season))
        self.names={r["team_id"]:r["team_name"] for r in conn.execute("SELECT team_id,team_name FROM football_core.teams")}
        self.known=defaultdict(set)
        self.provider=defaultdict(set)
        for k,v in self.names.items(): self.known[norm(v)].add(k)
        for r in conn.execute("""SELECT a.team_id,a.alias_name,s.source_code FROM football_core.team_aliases a
                               LEFT JOIN operations.data_sources s USING(source_id)"""):
            key=norm(r["alias_name"])
            self.known[key].add(r["team_id"])
            if r["source_code"]==source: self.provider[key].add(r["team_id"])
        self.overrides={norm(r["provider_name"]):r["team_id"] for r in conn.execute(
            "SELECT provider_name,team_id FROM paco_feed.alias WHERE source=%s AND competition=%s",(source,competition))}
        self.members={r["team_id"] for r in conn.execute("SELECT team_id FROM football_core.team_competition_entries WHERE competition_season_id=%s",(self.edition,))}
        self.pairs=defaultdict(set)
        self.identity={}
        self.catalog={}
        self.external={}
        self.updated={}
        self.reviews={(str(r["day"]),r["home_key"],r["away_key"]):r for r in conn.execute(
            "SELECT * FROM paco_feed.fixture_review WHERE edition_id=%s AND source=%s",(self.edition,source))}
        identity_sql="""SELECT DISTINCT ON(v.fixture_id) v.fixture_id,v.home_team_id,v.away_team_id
                FROM match_data.fixture_versions v WHERE v.edition_id=%s
                ORDER BY v.fixture_id,v.revision,v.fixture_version_id"""
        for r in conn.execute(identity_sql,(self.edition,)):
            self.identity[r["fixture_id"]]=(r["home_team_id"],r["away_team_id"])
        for r in conn.execute("SELECT fixture_id,home_team_id,away_team_id,updated_at FROM paco_feed.fixture WHERE edition_id=%s",(self.edition,)):
            self.updated[r["fixture_id"]]=r["updated_at"]
            self.identity[r["fixture_id"]]=(r["home_team_id"],r["away_team_id"])
        for r in conn.execute("SELECT * FROM paco_feed.effective_fixtures WHERE edition_id=%s",(self.edition,)):
            fid=r["fixture_id"]
            self.catalog[fid]=r
            if fid in self.identity:
                sides=self.identity[fid]
                self.members.update(sides)
                self.pairs[sides].add(fid)
        if source=="xg":
            for r in conn.execute("""SELECT m.external_id,m.fixture_id FROM match_data.fixture_source_ids m
                    JOIN operations.data_sources s USING(source_id) WHERE s.source_code='xg'"""):
                self.external[r["external_id"]]=r["fixture_id"]
        for r in conn.execute("SELECT external_id,fixture_id FROM paco_feed.fixture_map WHERE source=%s",(source,)):
            self.external[r["external_id"]]=r["fixture_id"]

    def team(self,name):
        key=norm(name)
        if key in self.overrides: return self.overrides[key]
        for pool in (self.provider[key],self.known[key]):
            subset=pool & self.members
            if len(subset)==1: return next(iter(subset))
            if len(pool)==1: return next(iter(pool))
        return None

    def resolve(self,match,review=None):
        home,away=self.team(match.home),self.team(match.away)
        mapped=self.external.get(match.external_id)
        if review is not None:
            if mapped is not None and mapped!=review["fixture_id"]:
                raise InvalidRecord("review conflicts with stable provider ID")
            mapped=review["fixture_id"]
        if mapped is not None:
            if mapped not in self.identity: raise InvalidRecord("upstream ID points outside the edition")
            sides=self.identity[mapped]
            if any(v is not None and v!=expected for v,expected in zip((home,away),sides)):
                raise InvalidRecord("upstream ID conflicts with team identity")
            return mapped,*sides
        if home is None or away is None or home==away:
            raise InvalidRecord("unknown or ambiguous team alias")
        candidates=self.pairs[(home,away)]
        exact=[k for k in candidates if str(self.catalog[k]["local_match_date"])==match.day]
        if len(exact)==1: return exact[0],home,away
        if candidates: raise InvalidRecord("same clubs in edition on different dates or ambiguous repeated fixture")
        if home not in self.members or away not in self.members:
            # A globally unambiguous ID is sufficient only with a stable provider fixture ID.
            if not match.external_id: raise InvalidRecord("new edition participant needs a stable fixture ID")
        return None,home,away

    def apply(self,match,run_id,fetched,stream):
        if not (date.fromisoformat(self.season[:4]+"-05-01") <= date.fromisoformat(match.day) <=
                date(int(self.season[:4])+1,9,1)):
            raise InvalidRecord("match day outside competition season")
        if match.hg is not None and date.fromisoformat(match.day)>fetched.date():
            raise InvalidRecord("completed result dated after capture")
        review=self.reviews.get((match.day,norm(match.home),norm(match.away)))
        fid,h,a=self.resolve(match,review)
        payload=match.payload()
        if fid is not None:
            previous=self.db.execute("""SELECT fetched_at,payload FROM paco_feed.observation
                    WHERE fixture_id=%s AND source=%s AND stream=%s
                    ORDER BY fetched_at DESC,observation_id DESC LIMIT 1""",(fid,self.source,stream)).fetchone()
            if previous and previous["fetched_at"]>fetched:
                raise InvalidRecord("older capture than an accepted version of this provider record")
            if previous and previous["payload"]==payload: return False
        if fid in self.updated and self.updated[fid]>fetched:
            raise InvalidRecord("older capture than the effective fixture revision")
        old=self.catalog.get(fid,{})
        hg,ag=old.get("home_goals_90"),old.get("away_goals_90")
        approved_score=bool(review and match.hg is not None and
                            (review["approved_home_goals"],review["approved_away_goals"])==(match.hg,match.ag))
        if hg is not None and match.hg is not None and (hg,ag)!=(match.hg,match.ag) and not approved_score:
            raise InvalidRecord("regulation score conflicts with accepted evidence; review correction")
        if old.get("status")=="completed" and match.status not in {"completed","scheduled"}:
            raise InvalidRecord("settled match has contradictory status")
        if old.get("status")=="completed" and match.status=="scheduled":
            raise InvalidRecord("upstream still lists a completed match as scheduled")
        old_day=str(old.get("local_match_date"))
        if old_day!=match.day and old and not (match.external_id or review):
            raise InvalidRecord("reschedule requires a stable fixture identity")
        if fid is None: fid=one(self.db,"SELECT nextval('paco_feed.new_fixture_id')")
        merged={k:old.get(k) for k in CATALOG_FIELDS}
        had_score=hg is not None
        families=set(filter(None,(old.get("fixture_sources") or "").split("|")))
        family={"of":"openfootball"}.get(self.source,self.source)
        families.add(family)
        kickoff=match.kickoff
        if not kickoff and match.day==old_day: kickoff=old.get("kickoff_utc")
        if match.hg is not None: hg,ag=match.hg,match.ag
        merged.update(fixture_id=fid,edition_id=self.edition,competition=self.competition,season=self.season,
                      local_match_date=match.day,kickoff_utc=kickoff,home_team=self.names[h],away_team=self.names[a],
                      stage=old.get("stage") or match.stage,status=match.status,home_goals_90=hg,away_goals_90=ag,
                      fixture_sources="|".join(sorted(families)),fixture_source_families=len(families))
        if (not had_score or approved_score) and hg is not None:
            merged.update(score_basis=f"regulation score from {self.source} capture {run_id}",
                          agreeing_score_source_families=1,score_evidence_id=None,score_report_id=None)
        fields=CATALOG_FIELDS+["home_team_id","away_team_id","updated_at"]
        assignment=",".join(k+"=excluded."+k for k in fields if k!="fixture_id")
        self.db.execute("INSERT INTO paco_feed.fixture ("+",".join(fields)+") VALUES ("+
                        ",".join(["%s"]*len(fields))+") ON CONFLICT(fixture_id) DO UPDATE SET "+assignment,
                        [merged[k] for k in CATALOG_FIELDS]+[h,a,fetched])
        oid=one(self.db,"""INSERT INTO paco_feed.observation(fixture_id,source,stream,run_id,fetched_at,payload)
                VALUES (%s,%s,%s,%s,%s,%s) RETURNING observation_id""",(fid,self.source,stream,run_id,fetched,Jsonb(payload)))
        if match.external_id:
            self.db.execute("""INSERT INTO paco_feed.fixture_map (source,external_id,fixture_id) VALUES (%s,%s,%s)
                    ON CONFLICT(source,external_id) DO NOTHING""",(self.source,match.external_id,fid))
            self.external[match.external_id]=fid
        side_ids={"home":h,"away":a}
        stats=[(oid,fid,side_ids[s],s,code,values[i]) for code,values in match.team_stats.items()
               for i,s in enumerate(("home","away")) if values[i] is not None]
        if stats: self.db.cursor().executemany("INSERT INTO paco_feed.team_observation VALUES (%s,%s,%s,%s,%s,%s)",stats)
        players=[(oid,fid,side_ids[s],key,name,stat,val) for s,key,name,vs in match.players for stat,val in vs.items()]
        if players: self.db.cursor().executemany("INSERT INTO paco_feed.player_observation VALUES (%s,%s,%s,%s,%s,%s,%s)",players)
        lineups=[(oid,fid,side_ids[s],key,name,role,pos) for s,key,name,role,pos in match.lineups]
        if lineups: self.db.cursor().executemany("INSERT INTO paco_feed.lineup_observation VALUES (%s,%s,%s,%s,%s,%s,%s)",lineups)
        if review:
            self.db.execute("UPDATE paco_feed.quarantine SET resolved_at=clock_timestamp() WHERE issue_id=%s AND resolved_at IS NULL",(review["issue_id"],))
        self.updated[fid]=fetched
        self.identity[fid]=(h,a)
        self.catalog[fid]=merged
        self.pairs[h,a].add(fid)
        self.members.update((h,a))
        return True
