"""Public data adapters. No feed assigns observations a time before our capture."""
import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

# Football-Data CSV code, xGTables slug, OpenFootball slug, local timezone, API-Sports ID
COMPETITIONS = {
    "Premier League": ("E0", "epl", "en.1", "Europe/London", 39),
    "Serie A": ("I1", "serie-a", "it.1", "Europe/Rome", 135),
    "Ligue 1": ("F1", "ligue-1", "fr.1", "Europe/Paris", 61),
    "La Liga": ("SP1", "la-liga", "es.1", "Europe/Madrid", 140),
    "Bundesliga": ("D1", "bundesliga", "de.1", "Europe/Berlin", 78),
    "Eredivisie": ("N1", None, "nl.1", "Europe/Amsterdam", 88),
    "Primeira Liga": ("P1", None, "pt.1", "Europe/Lisbon", 94),
    "UEFA Champions League": (None, "ucl", None, None, 2),
    "UEFA Europa League": (None, "uel", None, None, 3),
    "UEFA Conference League": (None, "uecl", None, None, 848),
}
STAT_PAIRS = {"shots": ("HS", "AS"), "on_target": ("HST", "AST"), "corners": ("HC", "AC"),
              "yellow": ("HY", "AY"), "red": ("HR", "AR"), "fouls": ("HF", "AF")}

class InvalidRecord(ValueError):
    pass

@dataclass(frozen=True)
class Match:
    day: str
    home: str
    away: str
    status: str
    external_id: str = ""
    kickoff: str | None = None
    hg: int | None = None
    ag: int | None = None
    stage: str | None = None
    team_stats: dict = field(default_factory=dict)
    players: list = field(default_factory=list)
    lineups: list = field(default_factory=list)
    prices: dict = field(default_factory=dict)

    def __post_init__(self):
        date.fromisoformat(self.day)
        if not self.home.strip() or not self.away.strip() or self.home.casefold() == self.away.casefold():
            raise InvalidRecord("missing or identical clubs")
        if (self.hg is None) != (self.ag is None):
            raise InvalidRecord("partial regulation score")
        if self.hg is not None and (self.status != "completed" or min(self.hg, self.ag) < 0):
            raise InvalidRecord("inconsistent regulation result")
        if self.kickoff and datetime.fromisoformat(self.kickoff).utcoffset() is None:
            raise InvalidRecord("kickoff needs a timezone")

    def payload(self):
        return asdict(self)

def number(value):
    if value is None or str(value).strip() in {"", "-", "–"}:
        return None
    if isinstance(value, bool) or not str(value).strip().isdigit():
        raise InvalidRecord(f"invalid count {str(value)[:60]}")
    return int(value)

def timestamp(value):
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise InvalidRecord("timezone missing")
    return dt.astimezone(timezone.utc).isoformat()

def pairs(row, fields):
    return {stat: [number(row.get(h)), number(row.get(a))] for stat,(h,a) in fields.items()
            if number(row.get(h)) is not None or number(row.get(a)) is not None}

def fdcsv(row, competition):
    if row["Div"] != COMPETITIONS[competition][0]:
        raise InvalidRecord("wrong division")
    raw_day = row["Date"]
    day = datetime.strptime(raw_day, "%d/%m/%Y" if len(raw_day.split("/")[-1]) == 4 else "%d/%m/%y").date()
    hg, ag = number(row["FTHG"]), number(row["FTAG"])
    # CSV times do not carry an offset. The calendar adapter supplies timezone-aware kickoff.
    prices = {}
    for side in ["H","D","A"]:
        for prefix in ("B365","B365C","PS","PSC","Avg","AvgC","Max","MaxC"):
            v = row.get(prefix + side)
            if v and v.strip() not in {"-","–"}:
                try:
                    p = float(v)
                except ValueError as e:
                    raise InvalidRecord("invalid decimal odds") from e
                if not 1 <= p < 100_000:
                    raise InvalidRecord("invalid decimal odds")
                prices[prefix+side] = p
    return Match(str(day),row["HomeTeam"].strip(),row["AwayTeam"].strip(),
                 "completed" if hg is not None else "scheduled",hg=hg,ag=ag,
                 team_stats=pairs(row, STAT_PAIRS) if hg is not None else {}, prices=prices)

def xg(row, competition):
    state = row["status"]
    completed = {"full_time","after_extra_time","after_penalties"}
    if state in completed:
        status = "completed"
    elif state in {"unplayed","scheduled","not_started"}:
        status = "scheduled"
    elif state in {"postponed","cancelled","canceled","abandoned","suspended","awarded"}:
        status = {"canceled":"cancelled"}.get(state,state)
    else:
        raise InvalidRecord("unrecognized or in-progress provider state: "+state)
    hg,ag = (number(row.get(k)) if status=="completed" else None for k in ("home_goals_90","away_goals_90"))
    # Full-match aggregates include extra time for certain cup matches.
    stats = pairs(row, {"shots":("home_shots","away_shots"), "on_target":("home_shots_on_target","away_shots_on_target")}) if state=="full_time" else {}
    if not row["fixture_id"].isdigit():
        raise InvalidRecord("missing upstream fixture ID")
    return Match(row["date"],row["home"],row["away"],status,row["fixture_id"],timestamp(row.get("kickoff_utc")),
                 hg,ag,row.get("stage"),stats)

def openfootball(row, competition):
    score = row.get("score") or {}
    result = score.get("ft") if isinstance(score,dict) else score
    if result is not None and (not isinstance(result,list) or len(result)!=2):
        raise InvalidRecord("invalid full-time score")
    hg,ag = map(number,result or [None,None])
    zone = ZoneInfo(COMPETITIONS[competition][3])
    kickoff = None
    if row.get("time") and re.fullmatch(r"[0-9]{2}:[0-9]{2}",row["time"]):
        dt=datetime.fromisoformat(row["date"]+"T"+row["time"]).replace(tzinfo=zone)
        if dt.replace(fold=1).utcoffset()==dt.utcoffset():
            kickoff=dt.astimezone(timezone.utc).isoformat()
    return Match(row["date"],row["team1"],row["team2"],"completed" if hg is not None else "scheduled",
                 kickoff=kickoff,hg=hg,ag=ag,stage=row.get("round"))

def api_sports(row, competition):
    f=row["fixture"]
    if int(row["league"]["id"]) != COMPETITIONS[competition][4]:
        raise InvalidRecord("wrong upstream league")
    states={"FT":"completed","AET":"completed","PEN":"completed","NS":"scheduled","TBD":"scheduled",
            "PST":"postponed","CANC":"cancelled","ABD":"abandoned","SUSP":"suspended","AWD":"awarded","WO":"awarded"}
    short=f["status"]["short"]
    if short not in states:
        raise InvalidRecord("unsettled live fixture: "+short)
    sides=row["teams"]
    side_map={sides[k]["id"]:k for k in ("home","away")}
    total=row["score"].get("fulltime") or {}
    hg,ag=(number(total.get(k)) if states[short]=="completed" else None for k in ("home","away"))
    kick=timestamp(f.get("date")) if short!="TBD" else None
    day=f["date"][:10]
    if kick and COMPETITIONS[competition][3]:
        day=str(datetime.fromisoformat(kick).astimezone(ZoneInfo(COMPETITIONS[competition][3])).date())
    stats,players,lineups={},{},[]
    if short=="FT":
        codes={"Total Shots":"shots","Shots on Goal":"on_target","Corner Kicks":"corners",
               "Yellow Cards":"yellow","Red Cards":"red","Fouls":"fouls"}
        for team in row.get("statistics") or []:
            side=side_map[team["team"]["id"]]
            for item in team["statistics"]:
                code=codes.get(item["type"])
                if code and item["value"] is not None:
                    stats.setdefault(code,[None,None])[side=="away"]=number(item["value"])
        for team in row.get("players") or []:
            side=side_map[team["team"]["id"]]
            for person in team["players"]:
                athlete=person["player"]
                if athlete.get("id") is None:
                    continue
                for performance in person.get("statistics",[]):
                    vals={}
                    for group,key,code in (("games","minutes","minutes"),("shots","total","shots"),("shots","on","on_target")):
                        val=(performance.get(group) or {}).get(key)
                        if val is not None: vals[code]=number(val)
                    if vals: players[side,str(athlete["id"])]=[side,str(athlete["id"]),athlete["name"],vals]
    for team in row.get("lineups") or []:
        side=side_map[team["team"]["id"]]
        for field,role in (("startXI","starter"),("substitutes","substitute")):
            for item in team.get(field) or []:
                p=item["player"]
                if p.get("id") is not None:
                    lineups.append([side,str(p["id"]),p.get("name"),role,p.get("pos")])
    return Match(day,sides["home"]["name"],sides["away"]["name"],states[short],str(f["id"]),
                 kick,hg,ag,row["league"].get("round"),stats,list(players.values()),lineups)

def records(source, content, competition):
    """Yield (row locator, Match or error, raw row). Top-level invalid documents fail the run."""
    if source in {"fd","xg"}:
        encoding="utf-8-sig"
        try: decoded=content.decode(encoding)
        except UnicodeDecodeError:
            if source!="fd": raise
            decoded=content.decode("cp1252")
        raw=csv.DictReader(io.StringIO(decoded,newline=""))
        required=({"Date","Div","FTHG","FTAG","HomeTeam","AwayTeam"} if source=="fd" else
                  {"fixture_id","date","status","home","away","home_goals_90","away_goals_90"})
        if not required.issubset(raw.fieldnames or []):
            raise ValueError("unexpected CSV columns")
        fn=fdcsv if source=="fd" else xg
        start=2
    else:
        data=json.loads(content)
        if source=="of":
            raw=data["matches"]
            fn=openfootball
        else:
            if data.get("errors"):
                raise ValueError("provider rejected the request (check subscription, quota and season)")
            raw=data["response"]
            if (data.get("paging") or {}).get("total",1)>1:
                raise ValueError("truncated upstream fixture page")
            fn=api_sports
        if not isinstance(raw,list): raise ValueError("unexpected provider document")
        start=0
    for i,row in enumerate(raw,start):
        if not row or isinstance(row,dict) and not any(v for v in row.values()): continue
        try: mapped=fn(row,competition)
        except (ValueError,TypeError,KeyError,AttributeError,IndexError) as err:
            yield str(i),InvalidRecord(str(err)),row
        else:
            yield str(i),mapped,row

def feeds(season, competition, sources, today, api_key=False):
    fd,slug,of,_,league=COMPETITIONS[competition]
    if fd and "fd" in sources:
        code=f"{season%100:02d}{(season+1)%100:02d}"
        yield "fd",f"https://www.football-data.co.uk/mmz4281/{code}/{fd}.csv"
    if "of" in sources and of:
        yield "of",f"https://raw.githubusercontent.com/openfootball/football.json/master/{season}-{(season+1)%100:02d}/{of}.json"
    if slug and "xg" in sources:
        yield "xg",f"https://www.xgtables.io/data/v1/{slug}/{season}/fixtures.csv"
    if api_key and "api" in sources:
        from datetime import timedelta
        start,end=today-timedelta(days=3),today+timedelta(days=2)
        yield "api",f"https://v3.football.api-sports.io/fixtures?league={league}&season={season}&from={start}&to={end}&timezone=UTC"
