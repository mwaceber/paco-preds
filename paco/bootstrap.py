"""Initialize a local database and restore the verified private data release."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
from .paths import DBNAME, PGDATA, PORT, RELEASE, ROOT, RUNTIME, SOCKET, dsn

RELEASE_HASH = "4b4c1975e7ac58d9638180af0590092daf765b05ec623eb093b6a296cf09a3aa"

def command(*parts, cwd=None, capture=False):
    return subprocess.run(list(map(str, parts)), cwd=cwd, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None)

def query(sql):
    return command("psql", "-XAt", "--set=ON_ERROR_STOP=1", "--dbname", dsn(), "-c", sql, capture=True).stdout.strip()

def unpack():
    if (RELEASE / ".verified").is_file() and (RELEASE / ".verified").read_text().strip() == RELEASE_HASH:
        return
    archive = ROOT / "data/release.zip"
    with archive.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != RELEASE_HASH:
            raise SystemExit("The release.zip checksum differs from the approved release.")
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        staging = Path(tmp) / "release"
        with zipfile.ZipFile(archive) as source:
            source.extractall(staging)
        (staging / ".verified").write_text(RELEASE_HASH)
        if RELEASE.exists():
            raise SystemExit(f"Unrecognized release in {RELEASE}. Move it aside before restoring.")
        staging.rename(RELEASE)

def cluster(stop=False):
    if os.environ.get("PACO_DSN"):
        return
    bindir = Path(command("pg_config", "--bindir", capture=True).stdout.strip())
    SOCKET.mkdir(mode=0o700, exist_ok=True)
    if SOCKET.is_symlink() or SOCKET.stat().st_uid != os.getuid() or SOCKET.stat().st_mode & 0o077:
        raise SystemExit("Project socket directory must be private and owned by the current user.")
    ctl = bindir / "pg_ctl"
    if not (PGDATA / "PG_VERSION").exists():
        if stop:
            return
        with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
            staging = Path(tmp) / "db"
            command(bindir / "initdb", "-D", staging, "--auth-local=peer", "--auth-host=scram-sha-256", "--encoding=UTF8", "--locale=C.UTF-8")
            with (staging / "postgresql.conf").open("a") as conf:
                conf.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{SOCKET}'\nport = {PORT}\ntimezone = 'UTC'\n")
            staging.rename(PGDATA)
    active = subprocess.run(["pg_isready","-q","-h",str(SOCKET),"-p",str(PORT)]).returncode == 0
    if active and not stop:
        actual=command("psql","-XAt","-h",SOCKET,"-p",PORT,"-d","postgres","-c","show data_directory",capture=True).stdout.strip()
        if Path(actual).resolve()!=PGDATA.resolve():
            raise SystemExit("The project socket belongs to a different database cluster.")
    if stop:
        if active:
            command(ctl, "-D", PGDATA, "-m", "fast", "-w", "stop")
        return
    if not active:
        # Derive the socket on each start so the project can be moved when stopped.
        command(ctl, "-D", PGDATA, "-l", RUNTIME / "postgres.log", "-o", f"-k {SOCKET}", "-w", "start")
    conn_args = ["-h", SOCKET, "-p", PORT]
    exists = command("psql", "-XAt", *conn_args, "-d", "postgres", "-c",
                     "SELECT 1 FROM pg_database WHERE datname='paco_preds'", capture=True).stdout.strip()
    if not exists:
        command("createdb", *conn_args, DBNAME)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup","start-db","stop-db","dsn"], default="setup", nargs="?")
    opt = parser.parse_args()
    if opt.action == "dsn":
        print(dsn())
        return
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (RUNTIME / "bootstrap.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        cluster(opt.action == "stop-db")
        if opt.action != "setup":
            return
        unpack()
        if query("select to_regclass('football_core.teams') is null") == "t":
            if query("select count(*) from pg_namespace where nspname in ('paco','football_core','match_data','analytics','predictions','features','operations','market_data')") != "0":
                raise SystemExit("Existing partial schemas. Supply a dedicated empty database.")
            command("psql", "-Xq", "-v", "ON_ERROR_STOP=1", "-d", dsn(), "-f", "load.psql", cwd=RELEASE)
        command("psql","-Xq","-v","ON_ERROR_STOP=1","-d",dsn(),"-f",ROOT / "sql/app.sql",cwd=RELEASE)
        print("Paco Preds database ready.", flush=True)

if __name__ == "__main__":
    main()
