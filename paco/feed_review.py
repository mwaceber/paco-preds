"""Review quarantined evidence using explicit operator-supplied identity/provenance decisions."""
import argparse
import json
from urllib.parse import urlsplit
import psycopg
from psycopg.rows import dict_row
from .paths import dsn
from .feed import LOCK,SOURCES
from .feed_store import norm
from .feed_sources import COMPETITIONS,fdcsv,openfootball,xg,api_sports

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_subparsers(dest="action",required=True)
    issues=actions.add_parser("issues")
    issues.add_argument("--limit",type=int,default=15)
    alias=actions.add_parser("map-team")
    alias.add_argument("--competition",required=True,choices=COMPETITIONS)
    alias.add_argument("--provider-name",required=True)
    alias.add_argument("--team-id",required=True,type=int)
    player=actions.add_parser("map-player")
    player.add_argument("--external-id",required=True)
    player.add_argument("--player-id",required=True,type=int)
    for cmd in (alias,player):
        cmd.add_argument("--source",choices=SOURCES,required=True)
    fix=actions.add_parser("link-fixture")
    fix.add_argument("--issue-id",type=int,required=True)
    fix.add_argument("--fixture-id",type=int,required=True)
    fix.add_argument("--approve-regulation-score",action="store_true")
    for cmd in (alias,player,fix):
        cmd.add_argument("--reference",required=True,help="HTTPS URL supporting this reviewed identity or match correction")
    args=parser.parse_args(argv)
    if args.action!="issues":
        url=urlsplit(args.reference)
        if url.scheme!="https" or not url.hostname or url.username or url.password:
            parser.error("--reference must be a public HTTPS evidence URL")
    with psycopg.connect(dsn(),row_factory=dict_row) as c:
        if args.action=="issues":
            q="""SELECT q.issue_id,r.source,r.competition,q.row_key,q.reason,q.payload,r.url,r.fetched_at
                    FROM paco_feed.quarantine q JOIN paco_feed.run r USING(run_id)
                    WHERE q.resolved_at IS NULL ORDER BY q.issue_id DESC LIMIT %s"""
            for item in c.execute(q,(max(1,min(args.limit,500)),)): print(json.dumps(item,default=str))
            return
        c.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK,))
        if args.action=="link-fixture":
            issue=c.execute("""SELECT r.source,r.competition,q.payload FROM paco_feed.quarantine q
                             JOIN paco_feed.run r USING(run_id) WHERE issue_id=%s""",(args.issue_id,)).fetchone()
            target=c.execute("""SELECT fixture_id,edition_id,competition,season FROM paco_feed.effective_fixtures WHERE fixture_id=%s""",
                             (args.fixture_id,)).fetchone()
            if not issue or not target or issue["competition"]!=target["competition"]:
                parser.error("issue and fixture must exist and belong to the same competition")
            fn={"fd":fdcsv,"of":openfootball,"xg":xg,"api":api_sports}[issue["source"]]
            m=fn(issue["payload"],issue["competition"])
            year=int(target["season"][:4])
            if not f"{year}-05-01"<=m.day<=f"{year+1}-09-01":
                parser.error("fixture and observation are from different seasons")
            if args.approve_regulation_score and m.hg is None: parser.error("the selected evidence has no regulation score")
            goals=(m.hg,m.ag) if args.approve_regulation_score else (None,None)
            c.execute("""INSERT INTO paco_feed.fixture_review(source,edition_id,day,home_key,away_key,fixture_id,
                       approved_home_goals,approved_away_goals,issue_id,reference)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT(source,edition_id,day,home_key,away_key) DO UPDATE SET fixture_id=excluded.fixture_id,
                       approved_home_goals=excluded.approved_home_goals,approved_away_goals=excluded.approved_away_goals,
                       reference=excluded.reference,issue_id=excluded.issue_id,reviewed_by=current_user,reviewed_at=clock_timestamp()""",
                      (issue["source"],target["edition_id"],m.day,norm(m.home),norm(m.away),args.fixture_id,*goals,args.issue_id,args.reference))
            # Reconciliation marks the issue resolved only after the captured row actually passes validation.
            print("Decision saved. Reconcile the source with --force to apply it.")
            return
        if args.action=="map-team":
            canonical=args.team_id
            lookup=args.competition+"|"+norm(args.provider_name)
            c.execute("""INSERT INTO paco_feed.alias VALUES (%s,%s,%s,%s)
                       ON CONFLICT(source,competition,provider_name) DO UPDATE SET team_id=excluded.team_id""",
                      (args.source,args.competition,norm(args.provider_name),canonical))
        else:
            canonical=args.player_id
            lookup=args.external_id
            c.execute("""INSERT INTO paco_feed.player_map VALUES (%s,%s,%s)
                        ON CONFLICT(source,external_id) DO UPDATE SET player_id=excluded.player_id""",
                      (args.source,lookup,canonical))
        c.execute("""INSERT INTO paco_feed.mapping_audit(kind,source,lookup_key,canonical_id,reference)
                  VALUES (%s,%s,%s,%s,%s)""",(args.action,args.source,lookup,canonical,args.reference))
        print("Mapping recorded with the evidence URL.")

if __name__=="__main__":
    main()
