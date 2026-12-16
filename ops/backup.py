"""Encrypt a consistent SQLite snapshot to the operator's off-machine recipient."""
import os
import sqlite3
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

root=Path("/data/yoink")
dest=root/"backups"
dest.mkdir(mode=0o700,exist_ok=True)
os.umask(0o077)
with tempfile.TemporaryDirectory(dir=dest) as scratch:
    work=Path(scratch)
    with sqlite3.connect(f"file:{root}/state/jobs.sqlite?mode=ro",uri=True) as db, sqlite3.connect(work/"jobs.sqlite") as snapshot:
        db.backup(snapshot)
        assert snapshot.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    with tarfile.open(work/"snapshot.tar","w") as package:
        package.add(work/"jobs.sqlite",arcname="jobs.sqlite")
        package.add("/etc/yoink/api.env",arcname="api.env")
        if Path("/etc/yoink/port.json").exists():
            package.add("/etc/yoink/port.json",arcname="port.json")
        package.add(root/"library/catalog.json",arcname="library.json")
    encrypted=work/"snapshot.cms"
    subprocess.run(["openssl","cms","-encrypt","-binary","-aes-256-cbc","-outform","DER","-in",str(work/"snapshot.tar"),"-out",str(encrypted),"/etc/yoink/backup-recipient.pem"],check=True)
    encrypted.replace(dest/("state-"+str(time.time_ns())+".cms"))
for expired in sorted(dest.glob("state-*.cms"))[:-7]:
    expired.unlink()

