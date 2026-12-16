"""Decrypt and verify a workstation snapshot in an isolated private directory."""
import argparse
import io
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument("snapshot",type=Path)
parser.add_argument("--key",type=Path,required=True)
parser.add_argument("--openssl",default="openssl")
args=parser.parse_args()
clear=subprocess.check_output([args.openssl,"cms","-decrypt","-binary","-inform","DER","-in",str(args.snapshot),"-inkey",str(args.key)])
with tempfile.TemporaryDirectory(dir=args.key.parent) as scratch, tarfile.open(fileobj=io.BytesIO(clear)) as archive:
    names=set(archive.getnames())
    assert {"jobs.sqlite","api.env","library.json"} <= names <= {"jobs.sqlite","api.env","library.json","port.json"}
    path=Path(scratch)/"jobs.sqlite"
    path.write_bytes(archive.extractfile("jobs.sqlite").read())
    db=sqlite3.connect(path)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        print("Restored queue integrity verified;",db.execute("SELECT count(*) FROM jobs").fetchone()[0],"jobs")
    finally:
        db.close()

