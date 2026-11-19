"""Switch subsequent scoring and the active API registry to a prior local generation."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import uuid
import psycopg
from .paths import RUNTIME,dsn
from .registry import activate

def rollback(run):
    if Path(run).name!=run or run.startswith("."):
        raise ValueError("Supply an installed generation directory name")
    model=RUNTIME/"model"
    dest=model/"versions"/run
    version=json.loads((dest/"evaluation.json").read_text())["version"]
    with (RUNTIME/"refresh.lock").open("a") as guard, (model/".write.lock").open("a") as model_guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        fcntl.flock(model_guard,fcntl.LOCK_EX)
        old=os.readlink(model/"current")
        tmp=model/(".switch-"+uuid.uuid4().hex)
        try:
            with psycopg.connect(dsn()) as c:
                c.execute("select pg_advisory_xact_lock(76723410)")
                activate(c,version)
                tmp.symlink_to(Path("versions")/run)
                os.replace(tmp,model/"current")
        except BaseException:
            tmp.unlink(missing_ok=True)
            tmp.symlink_to(old)
            os.replace(tmp,model/"current")
            raise
    print("Active generation:",run)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    rollback(parser.parse_args().generation)
