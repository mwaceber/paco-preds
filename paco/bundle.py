"""Install a verified, pre-trained generation supplied with the private bundle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from .paths import ROOT,RUNTIME

def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def verify(directory):
    manifest=json.loads((directory/"files.json").read_text())
    if not manifest or any(Path(k).is_absolute() or ".." in Path(k).parts or checksum(directory/k)!=digest for k,digest in manifest.items()):
        raise ValueError("Incomplete or modified packaged model")
    return json.loads((directory/"manifest.json").read_text())["run_id"]

def restore():
    source=ROOT/"artifacts/model"
    version=verify(source)
    if Path(version).name!=version or version in ("",".",".."):
        raise ValueError("Invalid generation name")
    model=RUNTIME/"model"
    store=model/"versions"
    store.mkdir(parents=True,exist_ok=True)
    dest=store/version
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=store) as tmp:
            candidate=Path(tmp)/version
            shutil.copytree(source,candidate,ignore=shutil.ignore_patterns("files.json"))
            candidate.rename(dest)
    if not (model/"current").exists():
        (model/"current").symlink_to(Path("versions")/version,target_is_directory=True)
    for name in ("evaluation.json","forecasts.jsonl","replay.jsonl.gz","manifest.json"):
        if not (model/name).exists():
            (model/name).symlink_to(Path("current")/name)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["restore","verify"])
    if p.parse_args().action=="restore":
        restore()
    else:
        print(verify(ROOT/"artifacts/model"))
