"""Private Unix-socket importer. Only bounded public-domain Archive MP4 files qualify."""
import hashlib
import json
import os
import shutil
import socketserver
import subprocess
import time
from pathlib import Path
from archive import DETAIL, MAX_MEDIA, lookup, read_https
from store import ROOT, connect, now
from worker import probe

CACHE=ROOT/"sources"
SOCKET=Path(os.getenv("YOINK_SOURCE_SOCKET","/run/yoink-source/catalog.sock"))

def prune():
    for meta in CACHE.glob("*.json"):
        if time.time()-meta.stat().st_mtime<3600:
            continue
        entry=json.loads(meta.read_text())
        with connect() as db:
            active=db.execute("SELECT 1 FROM jobs WHERE url=? AND state IN ('queued','running')",(entry["url"],)).fetchone()
        if not active:
            meta.unlink(missing_ok=True)
            (CACHE/(meta.stem+".mp4")).unlink(missing_ok=True)

def acquire(url):
    if not DETAIL.fullmatch(url):
        raise ValueError()
    key=hashlib.sha256(url.encode()).hexdigest()
    meta=CACHE/(key+".json")
    media=CACHE/(key+".mp4")
    if meta.exists():
        os.utime(meta,None)
        return json.loads(meta.read_text())
    if len(list(CACHE.glob("*.json")))>=32 or shutil.disk_usage(CACHE).free<1024**3:
        raise ValueError()
    selected=lookup(url)
    data=read_https(selected["url"],MAX_MEDIA)
    if len(data)!=selected["size"]:
        raise ValueError()
    tmp=CACHE/(key+".partial")
    try:
        tmp.write_bytes(data)
        info=probe(tmp)
        video=next(s for s in info["streams"] if s["codec_type"]=="video" and s.get("codec_name")=="h264")
        if "mp4" not in info["format"]["format_name"] or not 0<int(video["height"])<=720:
            raise ValueError()
        formats=["mp4"]+(["mp3"] if any(s["codec_type"]=="audio" for s in info["streams"]) else [])
        item=dict(url=url,file=media.name,source="archive",title=selected["title"],height=video["height"],duration=float(info["format"]["duration"]),formats=formats)
        tmp.replace(media)
        tmp.write_text(json.dumps(item))
        tmp.replace(meta)
        return item
    finally:
        tmp.unlink(missing_ok=True)

class Request(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            url=self.rfile.readline(1024).decode().strip()
            data=acquire(url)
        except Exception:
            data={}
        try:
            self.wfile.write(json.dumps(data).encode())
        except OSError:
            pass

class CatalogServer(socketserver.UnixStreamServer):
    timeout=5

if __name__=="__main__":
    SOCKET.unlink(missing_ok=True)
    with CatalogServer(str(SOCKET),Request) as server:
        os.chmod(SOCKET,0o660)
        last=0
        while True:
            server.handle_request()
            if now()-last>=60:
                prune()
                last=now()

