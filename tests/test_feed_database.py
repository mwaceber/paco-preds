"""Exercise real PostgreSQL constraints and revisions inside a rolled-back transaction."""
import gzip
import hashlib
import io
import csv
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from paco.paths import dsn

@unittest.skipUnless(os.environ.get("PACO_TEST_DATABASE")=="1", "set PACO_TEST_DATABASE=1 after database setup")
class FeedDatabaseTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg.rows import dict_row
        self.db=psycopg.connect(dsn(),row_factory=dict_row)
        self.addCleanup(self.db.close)
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now=datetime.now(timezone.utc)
        override=patch("paco.feed.RUNTIME",Path(self.tmp.name))
        override.start()
        self.addCleanup(override.stop)

    def ingest(self,data,version=0):
        from paco.feed import ingest
        return ingest(self.db,"fd","urn:paco:test-result:"+self.id(),"Premier League",2016,
                      content=data,fetched=self.now+timedelta(seconds=version))[0]

    def test_replay_correction_and_bad_schema(self):
        sql="select * from paco_feed.effective_fixtures where fixture_id=2697986"
        header=b"Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HC,AC\n"
        content=header+b"E0,14/08/2016,Arsenal,Liverpool,3,4,5,5\n"
        first=self.ingest(content)
        self.assertEqual((first["applied"],first["status"]),(1,"ok"))
        stored=self.db.execute("""select s.relative_path,s.sha256 from paco_feed.snapshot s
            join paco_feed.run r using(snapshot_id) where r.run_id=%s""",(first["run_id"],)).fetchone()
        self.assertEqual(hashlib.sha256(gzip.decompress((Path(self.tmp.name)/stored["relative_path"]).read_bytes())).hexdigest(),stored["sha256"])
        second=self.ingest(content,1)
        self.assertEqual(second["status"],"unchanged")
        self.assertEqual(self.db.execute(sql).fetchone()["home_goals_90"],3)
        conflict=self.ingest(header+b"E0,14/08/2016,Arsenal,Liverpool,8,4,5,5\n",2)
        self.assertEqual(conflict["quarantined"],1)
        self.assertEqual(self.db.execute(sql).fetchone()["home_goals_90"],3)
        bad=self.ingest(b"<html>network error</html>",3)
        self.assertEqual(bad["status"],"failed")
        self.assertEqual(self.db.execute(sql).fetchone()["home_goals_90"],3)

    def test_stable_provider_id_follows_reschedule(self):
        from paco.feed import ingest
        cols="fixture_id date status home away home_goals_90 away_goals_90 kickoff_utc".split()
        def body(day):
            out=io.StringIO()
            w=csv.DictWriter(out,fieldnames=cols)
            w.writeheader()
            w.writerow(dict(fixture_id="90000000000001",date=day,status="unplayed",home="Arsenal FC",away="Liverpool FC",kickoff_utc=day+"T18:00:00Z"))
            return out.getvalue().encode()
        for i,day in enumerate(["2027-10-01","2027-10-08"]):
            result,_=ingest(self.db,"xg","urn:paco:test-reschedule:"+self.id(),"Premier League",2027,
                            content=body(day),fetched=self.now+timedelta(seconds=i))
            self.assertEqual(result["status"],"ok")
        f=self.db.execute("""select f.* from paco_feed.fixture_map m join paco_feed.effective_fixtures f using(fixture_id)
            where m.source='xg' and m.external_id='90000000000001'""").fetchall()
        self.assertEqual(len(f),1)
        self.assertEqual(str(f[0]["local_match_date"]),"2027-10-08")
