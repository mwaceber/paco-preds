"""Export the committed fixture and statistics revisions as a single model input snapshot."""
import os
from pathlib import Path
import psycopg
from .paths import RUNTIME, dsn
STATS={"shots":"shots","corners":"corners","yellow":"yellows","on_target":"on_target"}

def export(path):
    fields=", ".join(f"max(s.value) filter(where s.side='{side}' and s.stat_code='{code}') as {side}_{col}" for side in ("home","away") for code,col in STATS.items())
    sql=f"""copy (select f.fixture_id,f.competition,f.local_match_date,f.home_team_id,f.away_team_id,
            f.home_team,f.away_team,f.status,f.home_goals_90,f.away_goals_90,f.kickoff_utc,{fields}
            from paco_feed.fixture f left join paco_feed.team_stats s using(fixture_id)
            group by f.fixture_id order by f.fixture_id) to stdout with (format csv,header true)"""
    temp=path.with_suffix(".part")
    with psycopg.connect(dsn()) as c, temp.open("wb") as output, c.cursor().copy(sql) as stream:
        for block in stream:
            output.write(block)
    os.replace(temp,path)
def export_players(path):
    # The two observation streams retain source and capture time. Unresolved mappings
    # remain in the warehouse until a reviewer links the provider and canonical IDs.
    sql="""copy (select fixture_id,team_id,player_id,source,stat_code,value,null::text as selection_role,fetched_at
             from paco_feed.player_stats where player_id is not null
             union all select fixture_id,team_id,player_id,source,null,null,selection_role,fetched_at
             from paco_feed.lineups where player_id is not null order by 1,2,3,7,5)
             to stdout with(format csv,header true)"""
    temp=path.with_suffix(".part")
    with psycopg.connect(dsn()) as c,temp.open("wb") as output,c.cursor().copy(sql) as stream:
        for block in stream:
            output.write(block)
    os.replace(temp,path)

if __name__=="__main__":
    export(RUNTIME/"updates.csv")
    export_players(RUNTIME/"player_updates.csv")
