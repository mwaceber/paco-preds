"""Score issued predictions as new evidence arrives, retaining corrections."""
import math
import psycopg
from psycopg.rows import dict_row
from .paths import dsn

TEAM_METRICS={"shots":"shots","corners":"corners","on_target":"on_target","yellows":"yellow","goals":"goals"}
def outcome(f, match, values, identities, player_stats):
    code=f["market"]
    h,a=match["home_goals_90"],match["away_goals_90"]
    if code in ("1X2","btts","goals_ou","total_goals") and (h is None or a is None):
        return None,None
    if code=="1X2":
        return ("home" if h>a else "away" if h<a else "draw"),None
    if code=="btts":
        return ("yes" if h and a else "no"),int(bool(h and a))
    count=None
    if code=="goals_ou":
        count=h+a
    elif code.startswith("player_"):
        # Use provider-specific definitions for player shots. An absence requires explicit evidence.
        key={"player_on_target_wy":"wy_on_target","player_on_target_sb":"sb_on_target","player_on_target_api":"on_target","player_shots_api":"shots","player_shots_wy":"wy_shots","player_shots_sb":"sb_shots","player_minutes":"minutes","player_appearance":"minutes"}.get(code)
        count=player_stats.get((str(f["subject_id"]),key))
        if code=="player_appearance":
            # Require a measured minute count. Unknown participation remains ungraded.
            return (None,None) if count is None else (("appears" if count>0 else "absent"),int(count>0))
        if code=="player_minutes" and count is not None and not 0<count<=90:
            return None,None
    elif code.startswith(("team_","total_")):
        scope,metric=code.split("_",1)
        key=TEAM_METRICS.get(metric)
        home=h if key=="goals" else values.get(("home",key))
        away=a if key=="goals" else values.get(("away",key))
        if scope=="total":
            if home is not None and away is not None:
                count=home+away
        elif str(f["subject_id"])==str(identities.get("home_team_id")):
            count=home
        elif str(f["subject_id"])==str(identities.get("away_team_id")):
            count=away
    if count is None:
        return None,None
    line=f.get("line")
    if line is not None:
        return ("over" if count>line else "under" if count<line else "push"),float(count)
    return None,float(count)

def run(conn):
    # Retrospective predictions already carry their held-out outcomes.
    matches=conn.execute("""select distinct c.* from paco_feed.effective_fixtures c join paco.forecast f using(fixture_id)
                            where c.status='completed' and f.details->>'mode'='pre_match'""").fetchall()
    n=0
    for m in matches:
        fid=m["fixture_id"]
        ids=conn.execute("select * from paco_feed.fixture_identity where fixture_id=%s",(fid,)).fetchone()
        if not ids:
            ids=conn.execute("select home_team_id,away_team_id from match_data.fixture_versions where fixture_id=%s order by revision desc limit 1",(fid,)).fetchone() or {}
        values={}
        for row in conn.execute("select side,shots_for,shots_on_target,corners,yellows from analytics.team_match_facts where fixture_id=%s order by build_id",(fid,)):
            for code,col in (("shots","shots_for"),("on_target","shots_on_target"),("corners","corners"),("yellow","yellows")):
                if row[col] is not None:
                    values[row["side"],code]=row[col]
        for row in conn.execute("select side,stat_code,value from paco_feed.team_stats where fixture_id=%s",(fid,)):
            values[row["side"],row["stat_code"]]=row["value"]
        players={(str(r["player_id"]),r["stat_code"]):r["value"] for r in conn.execute("select player_id,stat_code,value from paco_feed.player_stats where fixture_id=%s and player_id is not null",(fid,))}
        revision=conn.execute("select max(observation_id) as rev from paco_feed.observation where fixture_id=%s",(fid,)).fetchone()["rev"]
        for r in conn.execute("select id,details from paco.forecast where fixture_id=%s and details->>'mode'='pre_match'",(fid,)):
            f=r["details"]
            label,val=outcome(f,m,values,ids,players)
            if label is None and val is None:
                continue
            evidence=f"fixture={fid}/release_score={m['score_evidence_id']}/revision={revision}/observed={label},{val}"
            prob=(f.get("probabilities") or {}).get(label)
            err=abs(f["mean"]-val) if f.get("mean") is not None and val is not None else None
            n+=conn.execute("""insert into paco.settlement(forecast_id,observed_label,observed_value,evidence,log_loss,absolute_error)
                         values(%s,%s,%s,%s,%s,%s) on conflict do nothing""",
                         (r["id"],label,val,evidence,-math.log(max(prob,1e-15)) if prob is not None else None,err)).rowcount
    return n
if __name__=="__main__":
    with psycopg.connect(dsn(),row_factory=dict_row) as conn:
        print("New settlements:",run(conn))
