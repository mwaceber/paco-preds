"""Fetch, archive, validate and reconcile football data; run locally with python -m paco.feed."""
import argparse
import gzip
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .feed_sources import COMPETITIONS, InvalidRecord, feeds, records
from .feed_store import Edition, init, one
from .paths import ROOT, RUNTIME, dsn

LOCK=7_901_883_315
MAX_BODY=24*1024*1024
SOURCES=("fd","of","xg","api")

def fetch(url,key=None):
    headers={"User-Agent":"PacoPreds/1.0 private football research"}
    if key:
        headers["x-apisports-key"]=key
    request=urllib.request.Request(url,headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request,timeout=22) as response:
                content=response.read(MAX_BODY+1)
                if not content or len(content)>MAX_BODY: raise ValueError("empty or oversized upstream document")
                return content,datetime.now(timezone.utc)
        except urllib.error.HTTPError as e:
            if e.code not in {408,429,500,502,503,504} or attempt==2: raise
            retry=e.headers.get("Retry-After","")
            if retry.isdigit() and int(retry)>30: raise
            time.sleep(int(retry) if retry.isdigit() else 2**attempt)
        except (urllib.error.URLError,TimeoutError):
            if attempt==2: raise
            time.sleep(2**attempt)

def archive(conn,content):
    digest=hashlib.sha256(content).hexdigest()
    rel=Path("feed","raw",digest[:2],digest+".gz")
    target=RUNTIME/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as temp:
            name=temp.name
            try:
                temp.write(gzip.compress(content,compresslevel=5,mtime=0))
                temp.flush()
                os.fsync(temp.fileno())
            except BaseException:
                os.unlink(name)
                raise
        os.replace(name,target)
    return one(conn,"""INSERT INTO paco_feed.snapshot(sha256,size_bytes,relative_path)
                    VALUES (%s,%s,%s) ON CONFLICT(sha256) DO UPDATE SET sha256=excluded.sha256
                    RETURNING snapshot_id""",(digest,len(content),str(rel)))

def ingest(conn,source,url,comp,year,*,content=None,fetched=None,force=False,api_key=None,stream="fixtures"):
    run=one(conn,"INSERT INTO paco_feed.run (source,url,competition) VALUES (%s,%s,%s) RETURNING run_id",(source,url,comp))
    try:
        if content is None:
            content,fetched=fetch(url,api_key if source=="api" else None)
        if fetched is None or fetched.utcoffset() is None or fetched>datetime.now(timezone.utc)+timedelta(minutes=5):
            raise ValueError("capture time must include its timezone and cannot be in the future")
        snap=archive(conn,content)
        conn.execute("UPDATE paco_feed.run SET snapshot_id=%s,fetched_at=%s WHERE run_id=%s",(snap,fetched,run))
        previous=conn.execute("""SELECT snapshot_id,fetched_at FROM paco_feed.run WHERE url=%s AND run_id<>%s
                AND status IN ('ok','partial','unchanged') ORDER BY run_id DESC LIMIT 1""",(url,run)).fetchone()
        if previous and previous["fetched_at"]>fetched:
            raise ValueError("older snapshot than last accepted capture for this URL")
        if previous and previous["snapshot_id"]==snap and not force:
            conn.execute("UPDATE paco_feed.run SET status='unchanged',finished_at=clock_timestamp() WHERE run_id=%s",(run,))
            return {"run_id":run,"source":source,"competition":comp,"status":"unchanged","applied":0},[]
        applied=unchanged=bad=0
        detail_ids=[]
        with conn.transaction():
            edition=Edition(conn,source,comp,year)
            for locator,match,raw in records(source,content,comp):
                try:
                    if isinstance(match,InvalidRecord): raise match
                    changed=edition.apply(match,run,fetched,stream)
                    if changed: applied+=1
                    else: unchanged+=1
                    if source=="api" and stream=="fixtures" and match.external_id.isdigit():
                        detail_ids.append(match.external_id)
                except InvalidRecord as err:
                    bad+=1
                    conn.execute("INSERT INTO paco_feed.quarantine (run_id,row_key,reason,payload) VALUES (%s,%s,%s,%s)",
                                 (run,locator,str(err)[:300],Jsonb(raw)))
            if applied+unchanged+bad==0 and source!="api":
                raise ValueError("empty fixture feed")
            status="partial" if bad else "ok"
            conn.execute("""UPDATE paco_feed.run SET status=%s,applied=%s,unchanged=%s,quarantined=%s,
                    finished_at=clock_timestamp() WHERE run_id=%s""",(status,applied,unchanged,bad,run))
        return {"run_id":run,"source":source,"competition":comp,"status":status,"applied":applied,
                "unchanged":unchanged,"quarantined":bad},detail_ids
    except Exception as err:
        error=f"{type(err).__name__}: {str(err)[:520]}"
        conn.execute("UPDATE paco_feed.run SET status='failed',error=%s,finished_at=clock_timestamp() WHERE run_id=%s",(error,run))
        return {"run_id":run,"source":source,"competition":comp,"status":"failed","error":error},[]

def run_hook(conn,no_hook=False):
    if no_hook: return
    head=one(conn,"SELECT coalesce(max(observation_id),0) FROM paco_feed.observation")
    if not head: return
    published=conn.execute("SELECT * FROM paco_feed.hook_state WHERE name='score'").fetchone()
    last_fit=conn.execute("SELECT * FROM paco_feed.hook_state WHERE name='fit'").fetchone()
    now=datetime.now(timezone.utc)
    # The first successful installation already trained the release. A regular weekly run
    # becomes due only when the feed acquired new observations since the previous training.
    if not last_fit:
        conn.execute("INSERT INTO paco_feed.hook_state VALUES ('fit',%s,0)",(now,))
    fit_due=bool(last_fit and head>last_fit["last_observation_id"] and now-last_fit["last_success"]>=timedelta(days=7))
    if published and head<=published["last_observation_id"] and not fit_due: return
    status=conn.execute("SELECT EXISTS (SELECT FROM paco.model_runs WHERE active)").fetchone()
    if not next(iter(status.values())):
        print("Awaiting initial model promotion; pending observations are retained.",flush=True)
        return
    cmd=[str(ROOT/"scripts/refresh-models")]
    if not fit_due: cmd.append("--score-only")
    subprocess.run(cmd,cwd=ROOT,check=True,timeout=12*3600)
    for name in (["fit","score"] if fit_due else ["score"]):
        conn.execute("""INSERT INTO paco_feed.hook_state VALUES (%s,%s,%s) ON CONFLICT(name)
                      DO UPDATE SET last_success=excluded.last_success,last_observation_id=excluded.last_observation_id""",(name,now,head))

def cycle(conn,args):
    today=datetime.now(timezone.utc).date()
    year=args.season or today.year-(today.month<7)
    if year<2016 or year>today.year+1: raise ValueError("season outside project coverage")
    comps=args.competition or list(COMPETITIONS)
    sources=args.source or ["fd","of","xg"]
    key=os.environ.get("PACO_APISPORTS_KEY")
    if args.source==["api"] and not key and args.action!="replay": raise ValueError("PACO_APISPORTS_KEY is required for this adapter")
    conn.execute("UPDATE paco_feed.run SET status='failed',error='interrupted before completion',finished_at=clock_timestamp() WHERE status='running'")
    failures=0
    for comp in comps:
        tasks=list(feeds(year,comp,sources,today,api_key=bool(key)))
        if args.action=="replay":
            tasks=[(args.source[0],args.origin)]
        for src,url in tasks:
            params={}
            if args.action=="replay":
                params.update(content=Path(args.file).read_bytes(),fetched=datetime.fromisoformat(args.captured_at))
            result,details=ingest(conn,src,url,comp,year,force=args.force,api_key=key,**params)
            print(json.dumps(result),flush=True)
            failures+=result["status"]=="failed"
            if src=="api" and args.action!="replay" and result["status"]!="failed":
                # Poll unchanged fixture lists too: lineups and players can arrive later.
                if result["status"]=="unchanged":
                    raw_path=one(conn,"""SELECT relative_path FROM paco_feed.snapshot JOIN paco_feed.run USING(snapshot_id)
                                    WHERE run_id=%s""",(result["run_id"],))
                    content=gzip.decompress((RUNTIME/raw_path).read_bytes())
                    details=[str(row["fixture"]["id"]) for row in json.loads(content).get("response",[]) if row["fixture"].get("id")]
                for i in range(0,len(details),20):
                    detail_url="https://v3.football.api-sports.io/fixtures?ids="+"-".join(details[i:i+20])+"&timezone=UTC"
                    child,_=ingest(conn,src,detail_url,comp,year,stream="details",api_key=key)
                    print(json.dumps(child),flush=True)
                    failures+=child["status"]=="failed"
    run_hook(conn,args.no_hook)
    return failures

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["init","once","watch","replay","status"])
    p.add_argument("--season",type=int,help="season start year")
    p.add_argument("--competition",choices=COMPETITIONS,action="append")
    p.add_argument("--source",choices=SOURCES,action="append")
    p.add_argument("--interval",type=int,default=21600,help="seconds between completed polling cycles, default 21600")
    p.add_argument("--force",action="store_true",help="reconcile an unchanged capture, e.g. after alias review")
    p.add_argument("--no-hook",action="store_true",help="ingest now and leave forecasts pending")
    p.add_argument("--file")
    p.add_argument("--captured-at")
    p.add_argument("--origin")
    args=p.parse_args(argv)
    if args.interval<60: p.error("minimum polling interval is 60 seconds")
    if args.action=="replay" and not (args.season and len(args.competition or [])==1 and len(args.source or [])==1
            and args.file and args.origin and args.captured_at):
        p.error("replay requires one --source, --competition, --season, --file, --origin and --captured-at")
    if args.action in {"init","status"}:
        with psycopg.connect(dsn(),autocommit=True,row_factory=dict_row) as conn:
            if args.action=="init":
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK,))
                    init(conn)
            else:
                for r in conn.execute("SELECT * FROM paco_feed.run ORDER BY run_id DESC LIMIT 30"):
                    print(json.dumps(r,default=str))
        return 0
    import threading
    done=threading.Event()
    if args.action=="watch":
        for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_: done.set())
    while not done.is_set():
        try:
            with psycopg.connect(dsn(),autocommit=True,row_factory=dict_row) as conn:
                if not one(conn,"SELECT pg_try_advisory_lock(%s)",(LOCK,)):
                    if args.action!="watch": return 75
                    print("Another poll is active.",flush=True)
                else:
                    failures=cycle(conn,args)
                    if args.action!="watch": return 1 if failures else 0
        except Exception as err:
            if args.action!="watch": raise
            print(f"Cycle interrupted: {type(err).__name__}: {err}",file=sys.stderr,flush=True)
        done.wait(args.interval)
    return 0

if __name__=="__main__":
    sys.exit(main())
