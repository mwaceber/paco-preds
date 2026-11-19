import unittest
from datetime import date, datetime, timezone
from io import StringIO
import numpy as np

from paco.model_candidates import Fitted, metrics, score_probs
from paco.model_data import Form, make_data
from paco.model_sequence import FormTransformer
from paco.model_train import splits


class ModelChecks(unittest.TestCase):
    def test_dc_nonnegative_and_normalized(self):
        h=np.array([.05,.6,2.,8.])
        a=h[::-1]
        for market in ('1X2','btts','goals_ou'):
            for rho in (-.2,.2):
                p=score_probs(h,a,market,rho)
                self.assertTrue((p>0).all())
                np.testing.assert_allclose(p.sum(axis=1),1.)
        np.testing.assert_allclose(score_probs(h,a,'goals_ou',-.2),score_probs(h,a,'goals_ou',.2))

    def test_dates_never_overlap(self):
        days=np.repeat(np.arange(400),3)
        train,val,test=splits(days,np.ones(len(days)))
        self.assertLess(days[train].max(),days[val].min())
        self.assertLess(days[val].max(),days[test].min())

    def test_missing_is_not_zero(self):
        f=Form()
        base=np.ones((2,5))
        f.observe(date(2026,1,1),[[0,None,None,None,None],[0,None,None,None,None]])
        self.assertAlmostEqual(f.rates(base)[0,0],.8)
        self.assertEqual(f.rates(base)[0,1],1.)

    def test_brier_conventions(self):
        binary=metrics(Fitted('btts','class','unused'),np.array([0,1]),np.array([[.5,.5],[.5,.5]]),None)
        self.assertAlmostEqual(binary['brier'],.25)
        multi=metrics(Fitted('1X2','class','unused'),np.arange(3),np.ones((3,3))/3,None)
        self.assertAlmostEqual(multi['brier'],2/3)

    def test_same_day_results_cannot_affect_features(self):
        class TinyRelease:
            def __init__(self,first):
                self.first=first

            def rows(self,key):
                if key=='audit/match_index':
                    for n,day in enumerate(('2025-01-01','2025-01-01','2025-01-03'),1):
                        yield dict(fixture_id=str(n),competition='League',local_match_date=day,
                                   kickoff_utc='',status='completed',home_team='Club',away_team='Opponent',
                                   home_goals_90=str(self.first if n==1 else 1),away_goals_90='1')
                if key=='match_data/fixture_versions':
                    for n in range(1,4):
                        yield dict(fixture_id=str(n),home_team_id='11',away_team_id='22')
        cutoff=datetime(2026,1,1,tzinfo=timezone.utc)
        a=make_data(TinyRelease(0),None,cutoff)[2]['1X2']
        b=make_data(TinyRelease(7),None,cutoff)[2]['1X2']
        np.testing.assert_array_equal(a[1].x,b[1].x)
        self.assertFalse(np.array_equal(a[2].x,b[2].x))

    def test_transformer_backpropagation(self):
        net=FormTransformer(3)
        rng=np.random.default_rng(33)
        x=rng.random((7,82))
        y=np.arange(len(x))%3
        dw=net.gradients(x,y)
        for name,a in net.w.items():
            # A finite difference on the highest-magnitude component is sensitive
            # to disconnected attention paths, including key and query weights.
            i=np.unravel_index(np.argmax(abs(dw[name])),a.shape)
            saved=a[i]
            def loss():
                return -np.log(net.forward(x)[0][np.arange(len(x)),y]).mean()
            a[i]=saved+1e-5
            plus=loss()
            a[i]=saved-1e-5
            minus=loss()
            a[i]=saved
            self.assertAlmostEqual(dw[name][i],(plus-minus)/2e-5,places=5,msg=name)


if __name__=='__main__':
    unittest.main()
