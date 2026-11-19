"""CPU estimators and probability distributions used by the market tournament."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from catboost import CatBoostClassifier, CatBoostRegressor
from lightgbm import LGBMClassifier, LGBMRegressor
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom, poisson, skellam
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, PoissonRegressor, Ridge
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor
from .model_sequence import FormTransformer

SEED = 1904
TREES = ('Random forest','XGBoost','LightGBM','CatBoost')
JOINT = ('Independent Poisson scoreline','Dixon–Coles','Hierarchical scoreline','Joint neural scoreline')
REGULAR = ('Poisson regression','Negative binomial','Hierarchical count','Two-layer neural network')
RESULTS = ('1X2','goals_ou','btts')


def candidates(code,kind):
    if code in RESULTS:
        score_models = [m for m in JOINT if code != 'goals_ou' or m != 'Dixon–Coles']
        return ['Historical frequency','Logistic regression','Elo logistic',*TREES,'Two-layer neural network','Form-sequence Transformer',*score_models]
    if kind=='class':
        return ['Historical frequency','Logistic regression',*TREES,'Two-layer neural network']
    if kind=='minutes':
        return ['Mean minutes','Ridge regression',*TREES,'Two-layer neural network']
    return ['Constant Poisson',*REGULAR,*TREES]


def estimator(name,classification,nclasses=2):
    if name in ('Logistic regression','Elo logistic'):
        return make_pipeline(StandardScaler(),LogisticRegression(C=.5,max_iter=250))
    if name=='Ridge regression':
        return make_pipeline(StandardScaler(),Ridge(alpha=20))
    if name in ('Poisson regression','Negative binomial'):
        return make_pipeline(StandardScaler(),PoissonRegressor(alpha=.15,max_iter=200))
    if name=='Random forest':
        cls=RandomForestClassifier if classification else RandomForestRegressor
        return cls(n_estimators=40,max_depth=7,min_samples_leaf=22,max_features=.65,n_jobs=1,random_state=SEED)
    if name=='LightGBM':
        cls=LGBMClassifier if classification else LGBMRegressor
        return cls(n_estimators=55,num_leaves=15,min_child_samples=45,learning_rate=.06,
                   deterministic=True,force_col_wise=True,n_jobs=1,verbosity=-1,random_state=SEED)
    if name=='XGBoost':
        cls=XGBClassifier if classification else XGBRegressor
        return cls(n_estimators=55,max_depth=3,min_child_weight=15,learning_rate=.065,
                   n_jobs=1,random_state=SEED,tree_method='hist',verbosity=0)
    if name=='CatBoost':
        cls=CatBoostClassifier if classification else CatBoostRegressor
        return cls(iterations=60,depth=4,learning_rate=.08,thread_count=1,random_seed=SEED,
                   verbose=False,allow_writing_files=False)
    if name in ('Two-layer neural network','Joint neural scoreline'):
        cls=MLPClassifier if classification else MLPRegressor
        # Fixed epochs avoid early stopping on a random future-like validation split.
        return make_pipeline(StandardScaler(),cls(hidden_layer_sizes=(24,12),max_iter=28,
             batch_size=256,alpha=.08,learning_rate_init=.002,random_state=SEED))
    raise ValueError(f'Unknown estimator {name}')


def probabilities(p):
    p = np.clip(np.asarray(p,dtype=float),1e-9,1.)
    return p/p.sum(axis=1,keepdims=True)


def dispersion(y,mu):
    return float(np.clip(np.sum((y-mu)**2-mu)/max(1,np.sum(mu**2)),0.,3.))


def dc_rho(h,a,rho):
    low = -0.99/np.maximum(h,a)
    high = np.minimum(.99,.99/(h*a))
    return np.clip(rho,low,high)


def score_probs(h,a,code,rho=0.):
    # The four Dixon-Coles adjustments redistribute mass between 0:0, 0:1, 1:0, 1:1.
    d = dc_rho(h,a,rho) * np.exp(-h-a)*h*a
    if code == '1X2':
        p = np.column_stack((skellam.sf(0,h,a)+d,skellam.pmf(0,h,a)-2*d,skellam.cdf(-1,h,a)+d))
    else:
        q = (poisson.sf(2,h+a) if code=='goals_ou' else
             (1-np.exp(-h))*(1-np.exp(-a))-d)
        p = np.column_stack((q,1-q))
    return probabilities(p)


@dataclass
class Fitted:
    code: str
    kind: str
    name: str
    base: object = None
    model: object = None
    alpha: float = 0.
    rho: float = 0.
    scale: float = 1.

    def features(self,x):
        if self.name=='Elo logistic':
            return x[:,[0,1]]
        if self.code in RESULTS and self.name!='Form-sequence Transformer':
            return x[:,:46]
        return x

    def joint_means(self,x,prior):
        x=self.features(x)
        if self.name=='Hierarchical scoreline':
            home=prior*self.scale
            away=(x[:,16]+x[:,21])*.5*self.base
        elif self.name=='Joint neural scoreline':
            out=self.model.predict(x)
            home,away=out[:,0],out[:,1]
        else:
            home,away=(m.predict(x) for m in self.model)
        return np.clip(home,.05,8),np.clip(away,.05,8)

    def fit(self,x,y,prior,goals):
        x=self.features(x) if self.name!='Elo logistic' else x
        if self.name=='Form-sequence Transformer':
            self.model=FormTransformer(int(y.max())+1).fit(x,y)
        elif self.name=='Historical frequency':
            classes=int(y.max())+1
            base=(np.bincount(y.astype(int),minlength=classes)+1)/(len(y)+classes)
            group=x[:,36:46].argmax(axis=1)
            self.base=np.vstack([(np.bincount(y[group==i].astype(int),minlength=classes)+20*base) /
                                 (np.sum(group==i)+20) for i in range(10)])
        elif self.name in ('Constant Poisson','Mean minutes'):
            self.base=float(np.mean(y))
        elif self.name=='Hierarchical count':
            self.scale=float((y.sum()+2)/(prior.sum()+2))
            self.alpha=dispersion(y,np.clip(prior*self.scale,.02,None))
        elif self.name in JOINT:
            home,away=goals.T
            if self.name=='Hierarchical scoreline':
                self.scale=float((home.sum()+2)/(prior.sum()+2))
                self.base=float((away.sum()+2)/(((x[:,16]+x[:,21])*.5).sum()+2))
            elif self.name=='Joint neural scoreline':
                self.model=estimator(self.name,False).fit(x,goals)
            else:
                self.model=[estimator('Poisson regression',False).fit(x,col) for col in (home,away)]
            if self.name=='Dixon–Coles':
                h,a=self.joint_means(x,prior)
                def objective(rho):
                    r=dc_rho(h,a,rho)
                    tau=np.select([(home==0)&(away==0),(home==0)&(away==1),
                                   (home==1)&(away==0),(home==1)&(away==1)],
                                  [1-h*a*r,1+h*r,1+a*r,1-r],default=1.)
                    return -np.log(tau).sum()
                self.rho=float(minimize_scalar(objective,bounds=(-.2,.2),method='bounded').x)
        else:
            self.model=estimator(self.name,self.kind=='class').fit(self.features(x),y)
            if self.kind=='count' and self.name!='Poisson regression':
                self.alpha=dispersion(y,np.clip(self.model.predict(x),.02,None))
        return self

    def predict(self,x,prior):
        n=len(x)
        if self.name=='Historical frequency':
            return self.base[x[:,36:46].argmax(axis=1)]
        if self.name in JOINT:
            return score_probs(*self.joint_means(x,prior),self.code,self.rho)
        if self.kind=='class':
            return probabilities(self.model.predict_proba(self.features(x)))
        if self.name in ('Mean minutes','Constant Poisson'):
            mu=np.full(n,self.base)
        elif self.name=='Hierarchical count':
            mu=prior*self.scale
        else:
            mu=self.model.predict(x)
        return np.clip(mu,1.,90.) if self.kind=='minutes' else np.clip(mu,.02,120.)

    def dist(self,mu):
        if self.alpha<1e-6:
            return poisson(mu)
        size=1/self.alpha
        return nbinom(size,size/(size+mu))


def metrics(model,y,pred,line):
    result={'n':len(y)}
    if model.kind=='minutes':
        result.update(mae=float(np.abs(pred-y).mean()),rmse=float(np.mean((pred-y)**2)**.5))
        return result
    if model.kind=='count':
        dist=model.dist(pred)
        result.update(count_nll=float(-dist.logpmf(y).mean()),mae=float(abs(pred-y).mean()),
                      rmse=float(np.mean((pred-y)**2)**.5),
                      poisson_deviance=float(2*np.mean(np.where(y>0,y*np.log(np.maximum(y,1)/pred),0)-y+pred)),
                      interval90_coverage=float(np.mean((y>=dist.ppf(.05))&(y<=dist.ppf(.95)))))
        q=dist.sf(line)
        y=(y<=line).astype(int)
        pred=probabilities(np.column_stack((q,1-q)))
    labels=y.astype(int)
    truth=np.eye(pred.shape[1])[labels]
    result.update(log_loss=float(-np.log(np.clip(pred[np.arange(len(y)),labels],1e-15,1)).mean()),
                  brier=float(np.mean(np.sum((truth-pred)**2,axis=1)) if pred.shape[1]>2 else np.mean((truth[:,0]-pred[:,0])**2)),
                  accuracy=float(np.mean(labels==pred.argmax(axis=1))))
    return result


def calibration(prob,targets,labels):
    rows=[]
    for idx,label in enumerate(labels):
        for bucket in range(10):
            mask=(np.minimum((prob[:,idx]*10).astype(int),9)==bucket)
            if np.any(mask):
                rows.append(dict(label=label,lower=bucket/10,upper=(bucket+1)/10,n=int(mask.sum()),
                      mean_probability=float(prob[mask,idx].mean()),observed_rate=float((targets[mask]==idx).mean())))
    return rows
