import json
import unittest
from datetime import date
from paco.feed_sources import InvalidRecord, api_sports, fdcsv, feeds, openfootball, records, xg

class ParserTests(unittest.TestCase):
    def test_unknown_kickoff_and_observed_zero(self):
        r=fdcsv(dict(Div="E0",Date="14/08/2016",HomeTeam="Arsenal",AwayTeam="Liverpool",FTHG="3",FTAG="4",HC="0",AC=""),"Premier League")
        self.assertEqual((r.hg,r.ag,r.kickoff),(3,4,None))
        self.assertEqual(r.team_stats["corners"],[0,None])

    def test_cup_period_boundary(self):
        row=dict(fixture_id="214",date="2026-08-01",status="after_extra_time",home="A",away="B",
                 home_goals="3",away_goals="2",home_goals_90="2",away_goals_90="2",home_shots="19",away_shots="13")
        m=xg(row,"UEFA Europa League")
        self.assertEqual((m.hg,m.ag,m.team_stats),(2,2,{}))
        row.update(home_goals_90="",away_goals_90="")
        self.assertIsNone(xg(row,"UEFA Europa League").hg)

    def test_partial_score_is_quarantined(self):
        body=b"Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,04/09/2026,Club A,Club B,1,\n"
        locator,m,raw=next(records("fd",body,"Premier League"))
        self.assertEqual(locator,"2")
        self.assertIsInstance(m,InvalidRecord)

    def test_html_error_rejects_document(self):
        with self.assertRaises(ValueError): list(records("fd",b"<html>Error</html>","Serie A"))

    def test_local_calendar_time(self):
        r=openfootball(dict(date="2026-08-01",time="15:00",team1="A",team2="B"),"Eredivisie")
        self.assertEqual(r.kickoff,"2026-08-01T13:00:00+00:00")
        self.assertEqual(r.status,"scheduled")

    def test_all_ten_competitions_have_public_schedule_coverage(self):
        from paco.feed_sources import COMPETITIONS
        for comp in COMPETITIONS:
            data=list(feeds(2026,comp,["fd","of","xg"],date(2026,11,19)))
            self.assertTrue(any(src in {"of","xg"} for src,url in data))

    def test_player_shots_and_known_lineup(self):
        row={"fixture":{"id":200,"date":"2026-11-15T17:00:00Z","status":{"short":"FT"}},
             "league":{"id":39},"teams":{"home":{"id":1,"name":"A"},"away":{"id":2,"name":"B"}},
             "score":{"fulltime":{"home":1,"away":0}},
             "lineups":[{"team":{"id":1},"startXI":[{"player":{"id":23,"name":"Player A","pos":"F"}}]}],
             "players":[{"team":{"id":1},"players":[{"player":{"id":23,"name":"Player A"},
                       "statistics":[{"games":{"minutes":80},"shots":{"total":0,"on":None}}]}]}]}
        m=api_sports(row,"Premier League")
        self.assertEqual(m.players,[["home","23","Player A",{"minutes":80,"shots":0}]])
        self.assertEqual(m.lineups,[["home","23","Player A","starter","F"]])
        row["fixture"]["status"]["short"]="AET"
        self.assertFalse(api_sports(row,"Premier League").players)

    def test_provider_errors_not_empty_feed(self):
        with self.assertRaises(ValueError):
            list(records("api",json.dumps({"errors":{"requests":"quota exceeded"},"response":[]}).encode(),"La Liga"))
