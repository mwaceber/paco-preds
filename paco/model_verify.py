"""Check a model generation and independently recompute its held-out primary metrics."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path


def digest(stream):
    h=hashlib.sha256()
    for chunk in iter(lambda:stream.read(1024**2),b''):
        h.update(chunk)
    return h.hexdigest()


def count_log_mass(k,mu,alpha):
    if alpha<1e-6:
        return k*math.log(mu)-mu-math.lgamma(k+1)
    r=1/alpha
    return math.lgamma(k+r)-math.lgamma(r)-math.lgamma(k+1)+r*math.log(r/(r+mu))+k*math.log(mu/(r+mu))


def require(condition,message):
    if not condition:
        raise ValueError(message)


def verify(root,release=None):
    gen=(root/'current').resolve() if (root/'current').exists() else root
    manifest=json.loads((gen/'manifest.json').read_text())
    ev=json.loads((gen/'evaluation.json').read_text())
    for name,expected in manifest['sha256'].items():
        with (gen/name).open('rb') as stream:
            require(digest(stream)==expected,f'Incorrect artifact hash for {name}')
    for name,expected in manifest['implementation'].items():
        with Path(__file__).with_name(name).open('rb') as stream:
            require(digest(stream)==expected,f'Implementation hash changed for {name}')
    for key,name in [('updates','cumulative_updates'),('player_updates','player_updates')]:
        if name in manifest['sources']:
            with gzip.open(gen/'inputs'/(key+'.csv.gz'),'rb') as stream:
                require(digest(stream)==manifest['sources'][name],f'Input hash mismatch for {key}')
    if release:
        if release.is_file():
            # When trained on an unpacked release the verified keys name its CSV members.
            import zipfile
            from contextlib import ExitStack
            with ExitStack() as handles:
                archive=handles.enter_context(zipfile.ZipFile(release))
                for name,expected in manifest['sources'].items():
                    if name in ('cumulative_updates','player_updates'):
                        continue
                    stream=(archive.open(name+'.csv') if not name.endswith('.zip') else release.open('rb'))
                    with stream:require(digest(stream)==expected,f'Release hash mismatch for {name}')
        else:
            for name,expected in manifest['sources'].items():
                if name in ('cumulative_updates','player_updates'):continue
                with (release/(name+'.csv')).open('rb') as stream:
                    require(digest(stream)==expected,f'Release hash mismatch for {name}')
    markets={m['code']:m for m in ev['markets']}
    totals=defaultdict(float)
    counts=Counter()
    unique=set()
    for name,opener,mode in [('forecasts.jsonl',open,'pre_match'),('replay.jsonl.gz',gzip.open,'retrospective')]:
        with opener(gen/name,'rt') as stream:
            for line in stream:
                r=json.loads(line)
                key=(mode,r['market'],r['fixture_id'],r['subject_id'])
                require(key not in unique,f'Duplicate row: {key}')
                unique.add(key)
                code=r['market']
                m=markets[code]
                p=r['probabilities']
                scope='match' if r['subject_id'] is None else 'player' if code.startswith('player_') else 'team'
                require(r['mode']==mode and r['subject_kind']==scope,f'Invalid semantics: {key}')
                require(r['model']==m['champion'] and r['version']==ev['version'],f'Unknown model: {key}')
                require(set(p)==set(m['labels']),f'Unexpected labels: {key}')
                require(all(math.isfinite(v) and 0<=v<=1 for v in p.values()),f'Invalid probability: {key}')
                require(not p or abs(sum(p.values())-1)<1e-8,f'Invalid probability sum: {key}')
                counts[mode,code]+=1
                cutoff=datetime.fromisoformat(r['cutoff'])
                issued=datetime.fromisoformat(r['issued_at'])
                require(issued>=cutoff,f'Issued before cutoff: {key}')
                if mode=='retrospective':
                    y=r['observed']
                    if m['kind']=='class':
                        loss=-math.log(p[y])
                    elif m['kind']=='count':
                        loss=-count_log_mass(y,r['mean'],r['dispersion'])
                    else:
                        loss=abs(y-r['mean'])
                    totals[code]+=loss
    for code,m in markets.items():
        metric=m['metric']
        trials=m['models']
        champion=next(k for k in trials if k['name']==m['champion'])
        cut=m['split']
        require(cut['train']['end']<cut['validation']['start'] and cut['validation']['end']<cut['test']['start'],
                f'Overlapping splits in {code}')
        require(champion['validation'][metric]==min(t['validation'][metric] for t in trials),
                f'Selection differs from validation winner in {code}')
        n=counts['retrospective',code]
        require(n==cut['test']['n'] and n>0,f'Test count mismatch in {code}')
        require(abs(totals[code]/n-champion['test'][metric])<1e-7,f'Test metric mismatch in {code}')
    return dict(version=ev['version'],markets=len(markets),candidate_market_pairs=sum(len(m['models']) for m in markets.values()),
                prospective=sum(v for (mode,_),v in counts.items() if mode=='pre_match'),
                retrospective=sum(v for (mode,_),v in counts.items() if mode=='retrospective'),
                champions_checked=len(markets),unavailable=ev.get('unavailable_markets',[]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,default=Path('runtime/model'))
    parser.add_argument('--release',type=Path)
    args=parser.parse_args()
    print(json.dumps(verify(args.directory,args.release),indent=2))


if __name__=='__main__':main()
