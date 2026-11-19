"""Run the loopback-only API and its feed worker, with graceful signal handling."""
import argparse
import os
import signal
import socket
import subprocess
import sys
from .paths import ROOT,RUNTIME
import uvicorn

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8790)
    p.add_argument("--offline",action="store_true",help="Serve stored fixtures without polling providers")
    args=p.parse_args()
    os.chdir(ROOT)
    if not 1<=args.port<=65535:
        p.error("Invalid port")
    # Refuse a duplicate launch before starting another scheduler.
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        probe.bind(("127.0.0.1",args.port))
    RUNTIME.mkdir(mode=0o700,parents=True,exist_ok=True)
    subprocess.run([sys.executable,"-m","paco.bootstrap","start-db"],check=True)
    from .paths import dsn
    import psycopg
    with psycopg.connect(dsn()) as c:
        if not c.execute("select to_regclass('paco.model_runs') is not null").fetchone()[0]:
            raise SystemExit("Run scripts/install to restore the historical release first.")
    worker=None
    log=None
    if not args.offline:
        log=(RUNTIME/"feed.log").open("a")
        worker=subprocess.Popen([sys.executable,"-u","-m","paco.feed","watch"],stdout=log,stderr=subprocess.STDOUT,
                                start_new_session=True)
    print(f"Open http://127.0.0.1:{args.port}  |  Ctrl+C to stop",flush=True)
    try:
        uvicorn.run("paco.api:app",host="127.0.0.1",port=args.port,proxy_headers=False,access_log=False)
    finally:
        if worker is not None:
            try:
                os.killpg(worker.pid,signal.SIGTERM)
                worker.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(worker.pid,signal.SIGKILL)
                worker.wait()
            except ProcessLookupError:
                pass
            log.close()

if __name__=="__main__":
    main()
