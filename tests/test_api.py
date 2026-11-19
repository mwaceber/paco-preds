import os
import unittest
from fastapi.testclient import TestClient
from paco.api import app
from paco.registry import validate_forecast
from paco.settle import outcome

class DomainTests(unittest.TestCase):
    def test_regulation_and_missing_score(self):
        forecast={"market":"1X2"}
        self.assertEqual(outcome(forecast,{"home_goals_90":2,"away_goals_90":2},{},{},{}),("draw",None))
        self.assertEqual(outcome(forecast,{"home_goals_90":None,"away_goals_90":None},{},{},{}),(None,None))

    def test_over_under_and_player_identity(self):
        match={"home_goals_90":3,"away_goals_90":0}
        self.assertEqual(outcome({"market":"goals_ou","line":2.5},match,{},{},{}),("over",3))
        self.assertEqual(outcome({"market":"player_on_target_api","line":0.5,"subject_id":21},match,{},{},{("21","on_target"):0}),("under",0))

    def test_forecast_distribution_validation(self):
        with self.assertRaises(ValueError):
            validate_forecast({"fixture_id":1,"market":"1X2","probabilities":{"home":0.7,"draw":0.8}})

@unittest.skipUnless(os.getenv("PACO_TEST_DATABASE")=="1","integration test requires the restored warehouse")
class DatabaseAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None,None,None)

    def test_historical_archive_probability_normalization(self):
        item=self.client.get("/api/fixtures/20032431").json()
        forecasts=item["archive_forecasts"]
        self.assertTrue(forecasts)
        for f in forecasts:
            self.assertAlmostEqual(sum(f["probabilities"].values()),1,places=6)
        self.assertAlmostEqual(next(f for f in forecasts if f["market"]=="1X2")["probabilities"]["home"],.4438077,places=5)

    def test_filter_and_coverage(self):
        r=self.client.get("/api/fixtures",params={"q":"Arsenal","season":"2016/17","status":"completed","competition":"Premier League"})
        self.assertEqual(r.json()["total"],38)
        self.assertEqual(len(self.client.get("/api/coverage").json()["items"]),105)
        self.assertEqual(self.client.get("/api/fixtures/999999999999").status_code,404)
        self.assertEqual(self.client.get("/api/fixtures?page_size=-1").status_code,422)

    def test_monitor_and_static_site(self):
        self.assertEqual(self.client.get("/api/monitoring").status_code,200)
        self.assertIn("Paco Preds",self.client.get("/").text)
        self.assertEqual(self.client.get("/data/release.zip").status_code,404)
