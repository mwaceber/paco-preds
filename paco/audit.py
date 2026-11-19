"""Compare every historical base table to its release inventory and audit served issues."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from .paths import RELEASE,dsn

def checks():
    with psycopg.connect(dsn(),row_factory=dict_row) as c:
        c.execute("set transaction isolation level repeatable read read only")
        results=[]
        with (RELEASE/"audit/table_inventory.csv").open() as source:
            for r in csv.DictReader(source):
                if r["kind"]!="table":
                    continue
                name=r["schema"]+"."+r["object"]
                q=sql.SQL("select count(*) as n from {}.{}").format(sql.Identifier(r["schema"]),sql.Identifier(r["object"]))
                n=c.execute(q).fetchone()["n"]
                # New competition seasons may legitimately extend two reference tables.
                ok=n>=int(r["rows"]) if name in ("football_core.seasons","football_core.competition_seasons") else n==int(r["rows"])
                results.append({"check":name,"expected":int(r["rows"]),"actual":n,"pass":ok})
        for name,q in {
            "unique effective fixture IDs":"select count(*)-count(distinct fixture_id) as n from paco_feed.effective_fixtures",
            "two separate clubs":"select count(*) as n from paco_feed.effective_fixtures where home_team=away_team",
            "paired regulation scores":"select count(*) as n from paco_feed.effective_fixtures where (home_goals_90 is null)<>(away_goals_90 is null)",
            "validated relational constraints":"""select count(*) as n from pg_constraint k join pg_namespace n on n.oid=k.connamespace
                 where n.nspname in ('football_core','match_data','market_data','operations','features','analytics','predictions','paco','paco_feed') and not convalidated""",
            "archived win distributions sum to one":"""select count(*) as n from (select forecast_id from predictions.selection_probabilities
                 where result_code='win' group by forecast_id having abs(sum(probability)-1)>.00001) bad""",
            "active generation exists":"select abs(count(*)-1) as n from paco.model_runs where active",
            "issued distributions sum to one":"""select count(*) as n from paco.forecast f where jsonb_typeof(details->'probabilities')='object'
                and abs((select sum(value::double precision) from jsonb_each_text(details->'probabilities'))-1)>0.00001""",
        }.items():
            n=c.execute(q).fetchone()["n"]
            results.append({"check":name,"expected":0,"actual":n,"pass":n==0})
    return results

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--json",type=Path)
    args=p.parse_args()
    records=checks()
    if args.json:
        args.json.write_text(json.dumps(records,indent=2)+"\n")
    failed=[r for r in records if not r["pass"]]
    print(f"{len(records)-len(failed)} of {len(records)} database checks passed")
    for row in failed:
        print(row)
    raise SystemExit(bool(failed))
if __name__=="__main__":
    main()
