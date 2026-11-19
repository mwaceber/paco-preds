"""Transactional model publication, immutable issues, and dated model rollbacks."""
import argparse
import gzip
import json
import math
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from .paths import RUNTIME, dsn

def validate_forecast(row):
    p=row.get("probabilities") or {}
    if p and (any(not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in p.values()) or abs(sum(p.values())-1)>1e-5):
        raise ValueError(f"Invalid probability in fixture {row['fixture_id']}, market {row['market']}")
    if not p and row.get("mean") is None:
        raise ValueError("Forecast must include a distribution or expectation")
    if row.get("mean") is not None and (not math.isfinite(row["mean"]) or row["mean"]<0):
        raise ValueError("Invalid expected count")
    if int(row["fixture_id"])<1 or not row.get("market") or not row.get("model"):
        raise ValueError("Missing fixture, market or model")
    if not row.get("cutoff") or not row.get("issued_at"):
        raise ValueError("Missing cutoff or issue timestamp")
    for field in ("cutoff","issued_at"):
        if datetime.fromisoformat(row[field]).tzinfo is None:
            raise ValueError("Time zone required")

    if datetime.fromisoformat(row["cutoff"])>datetime.fromisoformat(row["issued_at"]):
        raise ValueError("Input cutoff is after forecast issuance")

def activate(conn,version):
    if not conn.execute("select 1 from paco.model_runs where version=%s",(version,)).fetchone():
        raise ValueError("Unknown model version")
    conn.execute("update paco.model_runs set active=false where active and version<>%s",(version,))
    conn.execute("update paco.model_runs set active=true where version=%s",(version,))

def publish(directory, replay=True):
    e=json.loads((directory/"evaluation.json").read_text())
    if not e.get("markets"):
        raise ValueError("No model evaluation accompanies this issue")
    version=e["version"]
    with psycopg.connect(dsn()) as c:
        c.execute("select pg_advisory_xact_lock(76723410)")
        c.execute("""insert into paco.model_runs(version,generated_at,evaluation) values(%s,%s,%s)
                     on conflict(version) do nothing""",(version,e["generated_at"],Jsonb(e)))
        c.execute("create temp table incoming(like paco.forecast excluding identity) on commit drop")
        c.execute("alter table incoming drop column id")
        streams=[("forecasts.jsonl",open,"pre_match")]
        if replay and (directory/"replay.jsonl.gz").exists():
            streams.append(("replay.jsonl.gz",gzip.open,"retrospective"))
        with c.cursor().copy("copy incoming(version,fixture_id,market,subject_kind,subject_id,issued_at,details) from stdin") as cp:
            for filename,reader,mode in streams:
                with reader(directory/filename,"rt") as src:
                    for line in src:
                        item=json.loads(line)
                        validate_forecast(item)
                        item.setdefault("mode",mode)
                        item.setdefault("version",version)
                        if item["mode"]!=mode:
                            raise ValueError("Forecast appears in the wrong issue stream")
                        if item["version"]!=version:
                            raise ValueError("Forecast and model version differ")
                        cp.write_row((version,item["fixture_id"],item["market"],item.get("subject_kind","match"),
                                      str(item["subject_id"]) if item.get("subject_id") is not None else "",
                                      item["issued_at"],Jsonb(item)))
        # A repeated job is equivalent. An existing issue with different contents signals corruption.
        missing=c.execute("""select 1 from (select distinct fixture_id from incoming) i
             left join paco_feed.effective_fixtures f using(fixture_id) where f.fixture_id is null limit 1""").fetchone()
        if missing:
            raise ValueError("Forecast references an unresolved fixture")
        collision=c.execute("""select 1 from incoming i join paco.forecast f using(version,fixture_id,market,subject_kind,subject_id,issued_at)
                               where f.details<>i.details limit 1""").fetchone()
        if collision:
            raise ValueError("Conflicting payload for an already issued forecast")
        inserted=c.execute("""insert into paco.forecast(version,fixture_id,market,subject_kind,subject_id,issued_at,details)
            select version,fixture_id,market,subject_kind,subject_id,issued_at,details from incoming on conflict do nothing""").rowcount
        activate(c,version)
    return inserted

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,default=RUNTIME/"model")
    p.add_argument("--without-replay",action="store_true")
    p.add_argument("--activate")
    args=p.parse_args()
    if args.activate:
        with psycopg.connect(dsn()) as c:
            c.execute("select pg_advisory_xact_lock(76723410)")
            activate(c,args.activate)
        print("Activated",args.activate)
    else:
        print("New forecast records:",publish(args.directory,not args.without_replay))

if __name__=="__main__":
    main()
