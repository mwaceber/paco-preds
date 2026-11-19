"""Pre-match examples reconstructed from canonical match days and stable entity IDs."""
from __future__ import annotations

import csv
import io
import itertools
import math
import zipfile
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np


STATS = ('goals', 'corners', 'shots', 'yellows', 'on_target')
GLOBAL = np.array([1.35, 5., 12., 2., 4.])
SCOPES = {
    '1X2': ('Match result', 'class', None, ('home', 'draw', 'away')),
    'goals_ou': ('Total goals over 2.5', 'class', 2.5, ('over', 'under')),
    'btts': ('Both teams to score', 'class', None, ('yes', 'no')),
    'total_goals': ('Total goals', 'count', 2.5, ('over', 'under')),
    'team_goals': ('Team goals', 'count', 1.5, ('over', 'under')),
    'team_corners': ('Team corners', 'count', 4.5, ('over', 'under')),
    'team_shots': ('Team shots', 'count', 9.5, ('over', 'under')),
    'team_yellows': ('Team yellow cards', 'count', 1.5, ('over', 'under')),
    'team_on_target': ('Team shots on target', 'count', 3.5, ('over', 'under')),
    'total_corners': ('Match corners', 'count', 9.5, ('over', 'under')),
    'total_shots': ('Match shots', 'count', 23.5, ('over', 'under')),
    'total_yellows': ('Match yellow cards', 'count', 3.5, ('over', 'under')),
    'total_on_target': ('Match shots on target', 'count', 8.5, ('over', 'under')),
    'player_shots_wy': ('Player shots · Wyscout', 'count', 1.5, ('over', 'under')),
    'player_shots_sb': ('Player shots · StatsBomb', 'count', 1.5, ('over', 'under')),
    'player_on_target_wy': ('Player shots on target · Wyscout', 'count', .5, ('over', 'under')),
    'player_on_target_sb': ('Player shots on target · StatsBomb', 'count', .5, ('over', 'under')),
    'player_on_target_api': ('Player shots on target · API-Football', 'count', .5, ('over', 'under')),
    'player_shots_api': ('Player shots · API-Football', 'count', 1.5, ('over', 'under')),
    'player_appearance': ('Player appearance', 'class', None, ('appears', 'absent')),
    'player_minutes': ('Player minutes given appearance', 'minutes', None, ()),
}
TEAM = ('team_goals', 'team_corners', 'team_shots', 'team_yellows', 'team_on_target')
MATCH = ('total_goals', 'total_corners', 'total_shots', 'total_yellows', 'total_on_target')


class Release:
    """Read regular CSV files or exact member names in a release ZIP."""
    def __init__(self, path):
        self.path = Path(path)
        self.archive = zipfile.ZipFile(path) if self.path.is_file() else None

    def rows(self, name):
        name = name + '.csv'
        stream = (io.TextIOWrapper(self.archive.open(name), encoding='utf-8-sig', newline='')
                  if self.archive else (self.path / name).open(encoding='utf-8-sig', newline=''))
        with stream:
            yield from csv.DictReader(stream)

    def close(self):
        if self.archive:
            self.archive.close()


def optional_int(value):
    return None if value in (None, '') else int(float(value))


@dataclass
class Fixture:
    id: int
    comp: str
    day: date
    kickoff: str
    status: str
    teams: tuple
    names: tuple
    stats: list = field(default_factory=lambda: [[None] * len(STATS) for _ in range(2)])


def load_fixtures(src, updates):
    fixtures = {}
    ids = {}
    wanted = set()
    for row in src.rows('audit/match_index'):
        fixture = int(row['fixture_id'])
        wanted.add(fixture)
        ids[fixture] = row
    for row in src.rows('match_data/fixture_versions'):
        fid = int(row['fixture_id'])
        if fid not in wanted:
            continue
        i = ids[fid]
        old = fixtures.get(fid)
        teams = (optional_int(row['home_team_id']), optional_int(row['away_team_id']))
        if old is not None or None in teams or not i['local_match_date']:
            continue
        f = Fixture(fid, i['competition'], date.fromisoformat(i['local_match_date']),
                    i['kickoff_utc'], i['status'], teams, (i['home_team'], i['away_team']))
        f.stats[0][0] = optional_int(i['home_goals_90'])
        f.stats[1][0] = optional_int(i['away_goals_90'])
        fixtures[fid] = f
    for row in src.rows('analytics/team_match_facts'):
        f = fixtures.get(int(row['fixture_id']))
        if not f or row['build_id'] != '1':
            continue
        tid = int(row['team_id'])
        if tid in f.teams:
            side = f.teams.index(tid)
            f.stats[side][1:] = [optional_int(row[k]) for k in ('corners','shots_for','yellows','shots_on_target')]
    if updates:
        with open(updates, newline='', encoding='utf-8-sig') as stream:
            for r in csv.DictReader(stream):
                fid = int(r['fixture_id'])
                old = fixtures.get(fid)
                teams = tuple(optional_int(r[k]) for k in ('home_team_id','away_team_id'))
                if None in teams or not r['local_match_date']:
                    continue
                f = Fixture(fid, r['competition'], date.fromisoformat(r['local_match_date']),
                            r.get('kickoff_utc',''), r['status'], teams, (r['home_team'],r['away_team']))
                if old and old.teams == teams:
                    f.stats = old.stats
                for side, prefix in enumerate(('home','away')):
                    for j, stat in enumerate(('goals_90', *STATS[1:])):
                        value = optional_int(r.get(prefix+'_'+stat))
                        if value is not None:
                            f.stats[side][j] = value
                fixtures[fid] = f
    return fixtures


def load_people(src, fixtures, updates=None, now=None):
    names = {int(r['player_id']): r['full_name'] for r in src.rows('football_core/players')}
    shots = defaultdict(dict)
    contracts = {r['contract_id']: (int(r['fixture_id']),int(r['team_id']),int(r['player_id']),
                 'player_shots_wy' if r['definition_id']=='7' else 'player_shots_sb')
                 for r in src.rows('market_data/contracts') if r['definition_id'] in ('7','8')}
    for r in src.rows('market_data/outcomes'):
        c = contracts.get(r['contract_id'])
        value = optional_int(r['value_numeric'])
        if c and c[0] in fixtures and r['status']=='final' and value is not None:
            fid, tid, pid, source = c
            shots[fid][(tid,pid,source)] = value
    report_fixture = {r['report_id']:int(r['fixture_id']) for r in src.rows('match_data/match_reports')
                      if r['family']=='player_stats' and int(r['fixture_id']) in fixtures}
    for r in src.rows('match_data/player_statistics'):
        if r['stat_id'] not in ('11','13') or r['period_code']!='regulation':
            continue
        fid=report_fixture.get(r['report_id'])
        if fid is not None:
            code='player_on_target_wy' if r['stat_id']=='11' else 'player_on_target_sb'
            val=optional_int(r['value'])
            if val is not None:
                shots[fid][int(r['team_id']),int(r['player_id']),code]=val
    appearances = defaultdict(dict)
    for r in src.rows('analytics/player_match_facts'):
        fid = int(r['fixture_id'])
        if fid not in fixtures or not r['started'] or r['build_id'] != '1':
            continue
        appearances[fid][int(r['team_id']),int(r['player_id'])] = (
            r['started'].lower() == 'true',optional_int(r['minutes']))
    confirmed = defaultdict(set)
    if updates:
        feed_people = defaultdict(dict)
        with open(updates,newline='',encoding='utf-8-sig') as stream:
            for r in csv.DictReader(stream):
                fid = int(r['fixture_id'])
                f = fixtures.get(fid)
                pid,tid = optional_int(r.get('player_id')),optional_int(r.get('team_id'))
                if f is None or pid is None or tid not in f.teams or not r.get('fetched_at'):
                    continue
                observed_at = datetime.fromisoformat(r['fetched_at'].replace('Z','+00:00'))
                if observed_at.tzinfo is None or observed_at>now:
                    continue
                key=(fid,tid,pid)
                value=optional_int(r.get('value'))
                stat=r.get('stat_code')
                role=r.get('selection_role')
                if role in ('starter','substitute'):
                    feed_people[key]['role']=role
                    if f.status=='scheduled' and f.kickoff and observed_at<datetime.fromisoformat(f.kickoff.replace('Z','+00:00')):
                        confirmed[fid,tid].add(pid)
                if f.status=='completed' and r.get('source')=='api' and value is not None:
                    if stat in ('shots','minutes','on_target'):
                        feed_people[key][stat]=value
        for (fid,tid,pid),item in feed_people.items():
            if fixtures[fid].status!='completed':
                continue
            minutes=item.get('minutes')
            appeared=(minutes is not None and minutes>0) or item.get('role')=='starter'
            if appeared and minutes is not None and 0<minutes<=90:
                appearances[fid][tid,pid]=(item.get('role')=='starter',minutes)
            if appeared:
                for stat in ('shots','on_target'):
                    if stat in item:
                        shots[fid][tid,pid,'player_'+stat+'_api']=item[stat]
    return names,shots,appearances,confirmed


class Form:
    def __init__(self):
        self.history = deque(maxlen=12)
        self.sums = np.zeros((2,len(STATS)))
        self.counts = np.zeros_like(self.sums)
        self.day = None

    def observe(self, day, values):
        values = np.array(values, dtype=float)
        self.history.append(values)
        good = np.isfinite(values)
        self.sums += np.nan_to_num(values)
        self.counts += good
        self.day = day

    def rates(self, base):
        prior = np.asarray(base)
        if not self.history:
            return prior
        values = np.asarray(self.history)
        return (np.nansum(values, axis=0) + 4 * prior) / (np.isfinite(values).sum(axis=0) + 4)


@dataclass(slots=True)
class Sample:
    fid: int
    day: int
    comp: str
    subject: int | None
    x: np.ndarray
    y: float | None
    prior: float
    goals: tuple | None = None


def make_data(src, updates, now, player_updates=None):
    fixtures = load_fixtures(src, updates)
    names, shots, appearances, confirmed = load_people(src, fixtures, player_updates, now)
    markets = {k: [] for k in SCOPES}
    comps = sorted(set(f.comp for f in fixtures.values()))
    team_forms = defaultdict(Form)
    league_forms = defaultdict(Form)
    team_comp = defaultdict(Form)
    last_player = {}
    team_last_squads = defaultdict(lambda: deque(maxlen=3))
    player_minutes = defaultdict(lambda: deque(maxlen=8))
    player_rates = defaultdict(lambda: deque(maxlen=12))
    ratings = defaultdict(lambda: 1500.)
    coverage = defaultdict(lambda: deque(maxlen=40))
    def covered(comp,code):
        days=coverage[comp,code]
        return len(days)>=30 and (today-days[-30]).days<=730
    today = now.date()
    def eligible_future(f):
        if f.status != 'scheduled':
            return False
        if f.kickoff:
            return datetime.fromisoformat(f.kickoff.replace('Z','+00:00')) > now
        return f.day > today

    for day, batch in itertools.groupby(sorted(fixtures.values(), key=lambda f:(f.day,f.id)),lambda f:f.day):
        fixtures_on_day = list(batch)
        observations = []
        for f in fixtures_on_day:
            future = eligible_future(f)
            # Conservative cutoff for reconstructed observations with date precision.
            past = f.status == 'completed' and day < today
            if not (future or past):
                continue
            league = league_forms[f.comp]
            base = (league.sums + GLOBAL * 20)/(league.counts+20)
            comp_enc = [float(f.comp == c) for c in comps]
            pair = []
            for i, tid in enumerate(f.teams):
                opp = f.teams[1-i]
                attack = team_forms[tid].rates(base)
                defense = team_forms[opp].rates(base)
                local = team_comp[tid,f.comp].rates(base)
                means = np.clip((attack[0]+defense[1]+local[0])/3, .04, None)
                rest = []
                for team in (tid,opp):
                    prev = team_forms[team].day
                    rest.append(min((day-prev).days,40) if prev else 40)
                x = np.array([float(i==0), (ratings[tid]-ratings[opp])/400, *rest,
                              math.log1p(len(team_forms[tid].history)), math.log1p(len(team_comp[tid,f.comp].history)),
                              *means, *attack.ravel(), *defense.ravel(), *local[0], *comp_enc],dtype=np.float32)
                pair.append((x,means))
                for j, code in enumerate(TEAM):
                    y = f.stats[i][j] if past else None
                    if y is not None or (future and covered(f.comp,code)):
                        markets[code].append(Sample(f.id, day.toordinal(),f.comp,tid,x,y,means[j]))
            x, hm = pair[0]
            _, am = pair[1]
            h, a = f.stats[0][0],f.stats[1][0]
            goals = (h,a) if past and h is not None and a is not None else None
            if goals or future:
                # Each token holds both clubs' goals for/against and evidence flags at
                # the corresponding lag (oldest to newest). Padding has a zero flag.
                sequence=np.zeros((6,6),dtype=np.float32)
                for side,tid in enumerate(f.teams):
                    history=list(team_forms[tid].history)[-6:]
                    for slot,entry in enumerate(history,6-len(history)):
                        gf,ga=entry[:,0]
                        if np.isfinite(gf) and np.isfinite(ga):
                            sequence[slot,3*side:3*side+3]=[min(gf,8)/3,min(ga,8)/3,1]
                score_x=np.r_[x,sequence.ravel()]
                for code, target in [('1X2', (0 if h>a else 1 if h==a else 2) if goals else None),
                                     ('btts', int(min(h,a)==0) if goals else None),
                                     ('goals_ou', int(h+a<=2) if goals else None)]:
                    markets[code].append(Sample(f.id,day.toordinal(),f.comp,None,score_x,target,hm[0],goals))
            for j, code in enumerate(MATCH):
                vals = [f.stats[i][j] for i in range(2)]
                y = sum(vals) if past and None not in vals else None
                if y is not None or (future and covered(f.comp,code)):
                    markets[code].append(Sample(f.id,day.toordinal(),f.comp,None,x,y,hm[j]+am[j],goals))
            ap = appearances.get(f.id,{})
            for i, tid in enumerate(f.teams):
                pool = {p for d,squad in team_last_squads[tid] if (day-d).days<=60 for p in squad
                        if last_player.get(p,(None,None))[1]==tid}
                observed = {pid: result for (t,pid),result in ap.items() if t==tid}
                complete = sum(s for s,_ in observed.values()) == 11 and len(observed)>11
                named = confirmed.get((f.id,tid),set())
                if future and named:
                    # Restrict an existing candidate pool to a *complete* published squad.
                    if len(named)>=12:
                        pool &= named
                for pid in sorted(pool):
                    prev_min = player_minutes[pid]
                    est = (sum(prev_min)+2*55)/(len(prev_min)+2)
                    days_since = (day-last_player[pid][0]).days
                    recent_squads = [s for d,s in team_last_squads[tid] if (day-d).days<=60]
                    fraction = sum(pid in s for s in recent_squads)/len(recent_squads)
                    bx = np.r_[pair[i][0],est,fraction,min(days_since,60)].astype(np.float32)
                    possible = future and (today-last_player[pid][0]).days<=60
                    # A deterministic fixture subsample controls training size for squad tasks.
                    if (past and complete and f.id%8==0) or possible:
                        val = int(pid not in observed) if past else None
                        markets['player_appearance'].append(Sample(f.id,day.toordinal(),f.comp,pid,bx,val,fraction))
                        minutes = observed.get(pid,(False,None))[1]
                        if possible or (minutes is not None and 0<minutes<=90):
                            markets['player_minutes'].append(Sample(f.id,day.toordinal(),f.comp,pid,bx,
                                                                  minutes if past else None,est))
                # A source-native player does not always have a linked appearance identity.
                # Define a separate candidate pool using previous source observations.
                for source in ('player_shots_wy','player_shots_sb','player_shots_api',
                               'player_on_target_wy','player_on_target_sb','player_on_target_api'):
                    actual = [(p,v) for (t,p,m),v in shots.get(f.id,{}).items() if t==tid and m==source]
                    prospective = ([(p,None) for p in pool if (p,source) in player_rates] if future else [])
                    for pid,y in actual+prospective:
                        hist = player_rates[pid,source]
                        if not hist or (day-hist[-1][0]).days>180:
                            continue
                        recent = player_minutes[pid]
                        est = (sum(recent)+110)/(len(recent)+2)
                        prior_events=1.2 if '_on_target_' in source else 3.
                        avg = (sum(v for _,v in hist)+prior_events)/(len(hist)+3)
                        bx = np.r_[pair[i][0],avg,est,len(hist)].astype(np.float32)
                        markets[source].append(Sample(f.id,day.toordinal(),f.comp,pid,bx,y,avg))
            if past:
                observations.append(f)
        for f in observations:
            h,a = f.stats[0][0], f.stats[1][0]
            if h is not None and a is not None:
                t,o = f.teams
                expected = 1/(1+10**(-(ratings[t]-ratings[o]+55)/400))
                change = 20*((1 if h>a else .5 if h==a else 0)-expected)
                ratings[t] += change
                ratings[o] -= change
            for i, tid in enumerate(f.teams):
                values = [f.stats[i],f.stats[1-i]]
                team_forms[tid].observe(day,values)
                team_comp[tid,f.comp].observe(day,values)
                for j, code in enumerate(TEAM):
                    if f.stats[i][j] is not None:
                        coverage[f.comp,code].append(day)
                    if None not in (f.stats[i][j],f.stats[1-i][j]):
                        coverage[f.comp,MATCH[j]].append(day)
            league_forms[f.comp].observe(day,f.stats)
            aps = appearances.get(f.id,{})
            for tid in f.teams:
                squad = set()
                for (team,pid),(started,mins) in aps.items():
                    if team!=tid:continue
                    last_player[pid] = (day,tid)
                    squad.add(pid)
                    if mins is not None and 0<mins<=90:
                        player_minutes[pid].append(mins)
                if sum(1 for (team,_),(start,_) in aps.items() if team==tid and start)==11 and len(squad)>11:
                    team_last_squads[tid].append((day,squad))
            for (tid,pid,source),v in shots.get(f.id,{}).items():
                player_rates[pid,source].append((day,v))
    return fixtures, names, markets, comps
