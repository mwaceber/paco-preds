"""Train, compare and issue immutable, local football forecast generations."""
from __future__ import annotations

import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[key] = '1'

import argparse
import csv
import fcntl
import gzip
import hashlib
import json
import multiprocessing as mp
import shutil
import sys
import tempfile
import warnings
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
from sklearn.exceptions import ConvergenceWarning

from .model_candidates import Fitted, calibration, candidates, metrics
from .model_data import Release, SCOPES, make_data

PROTOCOL = ('Chronological reconstruction from a later research snapshot. Days remain intact. '
            'Earlier fixture dates supply form; historical availability times are unverified. '
            'Selection uses validation only; the later held-out block is untouched by selection. '
            'Champions for future fixtures are refit on all eligible completed days. '
            'The separately recorded July 2025 source-vintage replay is available in the warehouse.')
WORK = {}


def daystr(day):
    return date.fromordinal(int(day)).isoformat()


def utcnow():
    return datetime.now(timezone.utc)


def write_json(path,value):
    with open(path,'w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def emit(stream,record):
    stream.write(json.dumps(record,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n')


def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):
            h.update(block)
    return h.hexdigest()


def source_fingerprint(release,updates,player_updates=None):
    names=['audit/match_index','analytics/team_match_facts','analytics/player_match_facts',
           'match_data/fixture_versions','football_core/players','market_data/contracts','market_data/outcomes','analytics/evaluation_metrics','match_data/match_reports','match_data/player_statistics']
    if release.is_file():
        sources={release.name:sha(release)}
    else:
        sources={key:sha(release/(key+'.csv')) for key in names}
    if updates:sources['cumulative_updates']=sha(updates)
    if player_updates:sources['player_updates']=sha(player_updates)
    return sources


def arrays(samples,kind):
    x=np.asarray([a.x for a in samples],dtype=np.float64)
    prior=np.asarray([a.prior for a in samples],dtype=float)
    y=np.asarray([a.y if a.y is not None else np.nan for a in samples],dtype=float)
    goals=np.array([a.goals if a.goals else (0,0) for a in samples],dtype=float)
    day=np.array([a.day for a in samples])
    return x,prior,y,goals,day


def splits(day,y):
    # Splitting on whole dates keeps both teams and all players of a fixture together.
    labeled=day[np.isfinite(y)]
    if len(set(labeled))<15:
        raise ValueError('Insufficient distinct labeled dates for chronological evaluation')
    first,second=np.quantile(labeled,[.65,.82],method='lower')
    mask=np.isfinite(y)
    train=mask&(day<=first)
    val=mask&(day>first)&(day<=second)
    test=mask&(day>second)
    if min(train.sum(),val.sum(),test.sum())<30:
        raise ValueError('Insufficient observations per chronological split')
    return train,val,test


def record_batch(stream,indices,samples,model,values,when,version,mode):
    _,kind,line,labels=SCOPES[model.code]
    if kind=='count':
        dist=model.dist(values)
        over=dist.sf(line)
        probs=np.column_stack((over,1-over))
        low,high=dist.ppf(.05),dist.ppf(.95)
    elif kind=='class':
        probs=values
    for j,idx in enumerate(indices):
        sample=samples[idx]
        f=WORK['fixtures'][sample.fid]
        if mode=='pre_match' and f.kickoff and datetime.fromisoformat(f.kickoff.replace('Z','+00:00'))<=when:
            continue
        subject_kind='match' if sample.subject is None else 'player' if model.code.startswith('player_') else 'team'
        name=(None if subject_kind=='match' else WORK['names'].get(sample.subject,str(sample.subject))
              if subject_kind=='player' else f.names[f.teams.index(sample.subject)])
        historical=mode=='retrospective'
        # Date-precision historical cutoffs express a source-day boundary, not a witnessed issuance.
        cutoff=(daystr(sample.day)+'T00:00:00+00:00' if historical else when.isoformat())
        record=dict(fixture_id=f.id,market=model.code,subject_kind=subject_kind,subject_id=sample.subject,
             subject_name=name,probabilities={lab:float(probs[j,k]) for k,lab in enumerate(labels)},
             mean=(None if kind=='class' else float(values[j])),model=model.name,issued_at=when.isoformat(),
             cutoff=cutoff,version=version,mode=mode,line=line)
        if kind=='count':
            record['interval90']=[int(low[j]),int(high[j])]
            record['dispersion']=model.alpha
        if historical:
            record['observed']=labels[int(sample.y)] if kind=='class' else sample.y
        emit(stream,record)


def run_market(code):
    warnings.filterwarnings('ignore',category=ConvergenceWarning)
    warnings.filterwarnings('ignore',message='X does not have valid feature names')
    samples=WORK['markets'][code]
    label,kind,line,labels=SCOPES[code]
    out=WORK['stage']/code
    out.mkdir()
    x,prior,y,goals,day=arrays(samples,kind)
    labeled=np.isfinite(y)
    metric={'class':'log_loss','count':'count_nll','minutes':'mae'}[kind]
    options=dict(code=code,label=label,kind=kind,line=line,labels=labels,metric=metric,
                 eligible_n=int(labeled.sum()),forecast_n=int((~labeled).sum()))
    if WORK['previous'] is not None:
        filepath=WORK['previous']/'champions'/f'{code}.joblib'
        if not filepath.exists():
            return code
        model=joblib.load(filepath)
    else:
        train,val,test=splits(day,y)
        def bounds(mask):
            d=day[mask]
            return dict(n=len(d),start=daystr(d.min()),end=daystr(d.max()),
                        fixtures=len({samples[i].fid for i in np.flatnonzero(mask)}))
        models=[]
        best=None
        allcomp=np.asarray([a.comp for a in samples])
        for name in candidates(code,kind):
            mod=Fitted(code,kind,name).fit(x[train],y[train],prior[train],goals[train])
            pred_val=mod.predict(x[val],prior[val])
            pred_test=mod.predict(x[test],prior[test])
            v=metrics(mod,y[val],pred_val,line)
            t=metrics(mod,y[test],pred_test,line)
            models.append(dict(name=name,validation=v,test=t))
            if best is None or v[metric]<best[0]:
                best=(v[metric],mod,pred_test)
        _,winner,p_test=best
        if kind=='count':
            over=winner.dist(p_test).sf(line)
            p_calib=np.column_stack((over,1-over))
            target=(y[test]<=line).astype(int)
        elif kind=='class':
            p_calib=p_test
            target=y[test].astype(int)
        comps=allcomp[test]
        bycomp={c:metrics(winner,y[test][comps==c],p_test[comps==c],line) for c in np.unique(comps)}
        with gzip.open(out/'replay.jsonl.gz','wt',encoding='utf-8',compresslevel=3) as stream:
            record_batch(stream,np.flatnonzero(test),samples,winner,p_test,WORK['now'],WORK['version'],'retrospective')
        options.update(champion=winner.name,split={'train':bounds(train),'validation':bounds(val),'test':bounds(test)},
                       models=models,calibration=calibration(p_calib,target,labels) if kind!='minutes' else [],
                       test_by_competition=bycomp)
        write_json(out/'evaluation.json',options)
        model=Fitted(code,kind,winner.name).fit(x[labeled],y[labeled],prior[labeled],goals[labeled])
        joblib.dump(model,out/'model.joblib',compress=3)
    future=np.flatnonzero(~labeled)
    with open(out/'forecasts.jsonl','w',encoding='utf-8') as stream:
        if len(future):
            pred=model.predict(x[future],prior[future])
            record_batch(stream,future,samples,model,pred,WORK['now'],WORK['version'],'pre_match')
    print(f'{code}: {int(labeled.sum())} observed, {len(future)} future · {model.name}',flush=True)
    return code


def cat_files(paths,output):
    with open(output,'wb') as out:
        for src in paths:
            if src.exists():
                with src.open('rb') as stream:
                    shutil.copyfileobj(stream,out)


def run(args):
    root=args.output.resolve()
    root.mkdir(parents=True,exist_ok=True)
    with (root/'.write.lock').open('a') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        previous=(root/'current').resolve(strict=True) if args.score_only else None
        if previous:
            manifest=json.loads((previous/'manifest.json').read_text())
            for name,expected in manifest['sha256'].items():
                if sha(previous/name)!=expected:
                    raise ValueError(f'Model artifact checksum mismatch: {name}')
        prev=json.loads((previous/'evaluation.json').read_text()) if previous else {}
        now=utcnow()
        run_id=now.strftime('%Y%m%dT%H%M%S')+'-'+uuid4().hex[:8]
        version=prev.get('version',run_id)
        # Exporters atomically replace mutable overlays. Freeze exactly the versions
        # used by this generation, including an empty snapshot if the source is empty.
        input_dir=tempfile.TemporaryDirectory(dir=root,prefix='.inputs-')
        frozen_inputs=Path(input_dir.name)
        for flag in ('updates','player_updates'):
            supplied=getattr(args,flag)
            if supplied:
                copy=frozen_inputs/(flag+'.csv')
                shutil.copyfile(supplied,copy)
                setattr(args,flag,copy)
        sources=source_fingerprint(args.release,args.updates,args.player_updates)
        implementation={name:sha(Path(__file__).with_name(name)) for name in
                        ('model_train.py','model_data.py','model_candidates.py','model_sequence.py')}
        source=Release(args.release)
        try:
            fixtures,names,markets,comps=make_data(source,args.updates,now,args.player_updates)
            vintage=list(source.rows('analytics/evaluation_metrics'))
        finally:
            source.close()
        if previous and prev['competitions']!=comps:
            raise ValueError('Competition set changed; run a full refit before issuing')
        versions=root/'versions'
        versions.mkdir(exist_ok=True)
        stage=Path(tempfile.mkdtemp(dir=versions,prefix='.building-'))
        WORK.update(fixtures=fixtures,names=names,markets=markets,now=now,version=version,stage=stage,previous=previous)
        try:
            if previous:
                keys=[r['code'] for r in prev['markets']]
            else:
                keys=[]
                for key in SCOPES:
                    observations=markets[key]
                    try:
                        days=np.array([s.day for s in observations])
                        targets=np.array([s.y if s.y is not None else np.nan for s in observations])
                        splits(days,targets)
                    except ValueError:
                        continue
                    keys.append(key)
                if not keys:
                    raise ValueError('No markets have enough labeled days for evaluation')
            if args.jobs==1:
                for code in keys:run_market(code)
            else:
                # POSIX fork shares read-only feature matrices between bounded CPU workers.
                with mp.get_context('fork').Pool(min(args.jobs,len(keys))) as pool:
                    list(pool.imap_unordered(run_market,keys))
            if previous:
                for name in ('evaluation.json','replay.jsonl.gz'):
                    os.link(previous/name,stage/name)
                shutil.copytree(previous/'champions',stage/'champions',copy_function=os.link)
            else:
                reports=[json.loads((stage/k/'evaluation.json').read_text()) for k in keys]
                vintage=[dict(cohort=r['cohort_key'],metric=r['metric_code'],value=float(r['value']),
                              n=int(r['sample_count'])) for r in vintage]
                write_json(stage/'evaluation.json',dict(version=version,generated_at=now.isoformat(),protocol=PROTOCOL,
                           competitions=comps,markets=reports,source_vintage_benchmark=vintage,
                           unavailable_markets=[k for k in SCOPES if k not in keys]))
                (stage/'champions').mkdir()
                for k in keys:os.replace(stage/k/'model.joblib',stage/'champions'/f'{k}.joblib')
                # Concatenated gzip members are a standard, stream-readable gzip file.
                cat_files([stage/k/'replay.jsonl.gz' for k in keys],stage/'replay.jsonl.gz')
            # Preserve the feature cutoff; stamp the actual post-fit issuance and
            # omit any fixture that kicked off while this build was running.
            issued=utcnow()
            with (stage/'forecasts.jsonl').open('w',encoding='utf-8') as output:
                for key in keys:
                    with (stage/key/'forecasts.jsonl').open() as source_file:
                        for row in source_file:
                            forecast=json.loads(row)
                            f=fixtures[forecast['fixture_id']]
                            if ((f.kickoff and datetime.fromisoformat(f.kickoff.replace('Z','+00:00'))<=issued)
                                or (not f.kickoff and f.day<=issued.date())):
                                continue
                            forecast['issued_at']=issued.isoformat()
                            emit(output,forecast)
            if any(frozen_inputs.iterdir()):
                (stage/'inputs').mkdir()
                for path in frozen_inputs.iterdir():
                    with path.open('rb') as src,gzip.open(stage/'inputs'/(path.name+'.gz'),'wb') as dest:
                        shutil.copyfileobj(src,dest)
            input_dir.cleanup()
            for k in keys:shutil.rmtree(stage/k)
            write_json(stage/'manifest.json',dict(run_id=run_id,model_version=version,generated_at=now.isoformat(),
                scoring_only=args.score_only,sources=sources,implementation=implementation,issued_at=issued.isoformat(),
                sha256={str(p.relative_to(stage)):sha(p) for p in stage.rglob('*') if p.is_file()}))
            dest=versions/run_id
            os.replace(stage,dest)
            link=root/f'.current-{run_id}'
            link.symlink_to(Path('versions')/run_id,target_is_directory=True)
            os.replace(link,root/'current')
            for filename in ('evaluation.json','forecasts.jsonl','replay.jsonl.gz','manifest.json'):
                target=root/filename
                if not target.is_symlink():
                    target.symlink_to(Path('current')/filename)
            print(f'Active model generation {run_id}',flush=True)
        finally:
            if stage.exists():shutil.rmtree(stage)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--updates',type=Path)
    parser.add_argument('--player-updates',type=Path)
    parser.add_argument('--output',type=Path,default=Path('runtime/model'))
    parser.add_argument('--score-only',action='store_true')
    parser.add_argument('--jobs',type=int,choices=(1,2,3,4),default=2)
    args=parser.parse_args()
    try:
        run(args)
    except BlockingIOError:
        parser.exit(2,'A model build is already in progress.\n')


if __name__=='__main__':
    main()
