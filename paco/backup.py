"""Create one consistent full database and artifact backup without stopping the local API."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
from pathlib import Path
import subprocess
import tarfile

import psycopg
from .feed import LOCK
from .paths import ROOT, RUNTIME, dsn

def make(target):
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    with psycopg.connect(dsn(), autocommit=True) as conn, (RUNTIME/"refresh.lock").open("a") as model_lock:
        conn.execute("select pg_advisory_lock(%s)", (LOCK,))
        fcntl.flock(model_lock, fcntl.LOCK_EX)
        conn.execute("select pg_advisory_lock(76723410)")
        subprocess.run(["pg_dump","-Fc","--dbname",dsn(),"-f",target/"database.dump"],check=True)
        with (target/"database.inventory").open("w") as out:
            subprocess.run(["pg_restore","-l",target/"database.dump"],stdout=out,check=True)
        with tarfile.open(target/"model-and-feeds.tgz","w:gz",compresslevel=4) as archive:
            for name in ("model","feed","updates.csv","player_updates.csv"):
                if (RUNTIME/name).exists():
                    archive.add(RUNTIME/name,arcname=name)
    with (target/"CHECKSUMS").open("w") as out:
        for name in ("database.dump","model-and-feeds.tgz"):
            with (target/name).open("rb") as entry:
                out.write(hashlib.file_digest(entry,"sha256").hexdigest()+"  "+name+"\n")
    (target/"VERIFIED").touch()
    print(target)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",nargs="?",type=Path,default=ROOT/"backups"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    make(p.parse_args().destination.resolve())
