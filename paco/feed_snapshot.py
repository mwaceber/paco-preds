"""Package/replay the verified inaugural live capture without a network connection."""
import argparse
import gzip
import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .feed import LOCK,MAX_BODY,ingest
from .feed_sources import COMPETITIONS
from .paths import ROOT,RUNTIME,dsn

DEFAULT=ROOT/"artifacts/feed/feed-2026-11-19.zip"
RELEASE_SHA256="e9b25b3ab2ae89b95eb4202656864b86de2df12c5de1ca0a0ae978e26252cb61"

def pack(c,args):
    rows=c.execute("""SELECT r.*,s.sha256,s.relative_path FROM paco_feed.run r JOIN paco_feed.snapshot s USING(snapshot_id)
                      WHERE r.run_id<=%s AND r.status IN ('ok','partial') ORDER BY run_id""",(args.through,)).fetchall()
    if not rows: raise ValueError("no accepted runs")
    index=[]
    args.path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=args.path.parent,suffix=".zip",delete=False) as temp:
        tmp=Path(temp.name)
    try:
        with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as out:
            seen=set()
            for r in rows:
                data=gzip.decompress((RUNTIME/r["relative_path"]).read_bytes())
                if hashlib.sha256(data).hexdigest()!=r["sha256"]: raise ValueError("stored capture failed hash check")
                if r["sha256"] not in seen:
                    out.writestr("captures/"+r["sha256"],data)
                    seen.add(r["sha256"])
                index.append(dict(season=args.season,competition=r["competition"],source=r["source"],url=r["url"],
                                  fetched_at=r["fetched_at"].isoformat(),sha256=r["sha256"]))
            out.writestr("manifest.json",json.dumps(index,indent=2)+"\n")
        os.replace(tmp,args.path)
    finally: tmp.unlink(missing_ok=True)
    print(f"Packaged {len(index)} captured documents in {args.path}")

def restore(c,path):
    if path.resolve()==DEFAULT.resolve():
        with path.open("rb") as archive_file:
            if hashlib.file_digest(archive_file,"sha256").hexdigest()!=RELEASE_SHA256:
                raise ValueError("the inaugural capture archive differs from its release checksum")
    checked=skipped=0
    with zipfile.ZipFile(path) as bundle:
        manifest=json.loads(bundle.read("manifest.json"))
        for row in manifest:
            digest=row["sha256"]
            if len(digest)!=64 or any(i not in "0123456789abcdef" for i in digest): raise ValueError("invalid digest")
            name="captures/"+digest
            if bundle.getinfo(name).file_size>MAX_BODY: raise ValueError("oversized snapshot")
            if row["competition"] not in COMPETITIONS or row["source"] not in {"fd","xg","of"}:
                raise ValueError("unknown capture source")
            data=bundle.read(name)
            if hashlib.sha256(data).hexdigest()!=digest: raise ValueError("corrupt capture: "+name)
        for row in manifest:
            at=datetime.fromisoformat(row["fetched_at"])
            exists=c.execute("""SELECT 1 FROM paco_feed.run WHERE url=%s AND status in ('ok','partial','unchanged')
                                AND fetched_at>=%s LIMIT 1""",(row["url"],at)).fetchone()
            if exists:
                skipped+=1
                continue
            result,_=ingest(c,row["source"],row["url"],row["competition"],row["season"],
                            content=bundle.read("captures/"+row["sha256"]),fetched=at)
            if result["status"]=="failed": raise ValueError(result["error"])
            checked+=1
    return checked,skipped

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["pack","restore"])
    p.add_argument("--path",type=Path,default=DEFAULT)
    p.add_argument("--through",type=int)
    p.add_argument("--season",type=int)
    args=p.parse_args()
    with psycopg.connect(dsn(),autocommit=True,row_factory=dict_row) as c:
        c.execute("SELECT pg_advisory_lock(%s)",(LOCK,))
        if args.action=="pack":
            if not args.season or not args.through: p.error("pack requires --season and --through (last run ID)")
            if args.path.resolve()==DEFAULT.resolve(): p.error("choose a new output with --path for custom capture packs")
            pack(c,args)
        else:
            restored,current=restore(c,args.path)
            print(f"Feed evidence ready: {restored} captures restored, {current} already current.")

if __name__=="__main__": main()
