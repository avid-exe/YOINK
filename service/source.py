"""Private Unix-socket importer. Only bounded public-domain Archive MP4 files qualify."""
from collections import deque
import hashlib
import json
import os
import shutil
import socketserver
import time
from pathlib import Path
from commons import HOSTS, lookup_image, title_from_url
from PIL import Image
from archive import DETAIL, MAX_MEDIA, lookup, read_https
from store import ROOT, connect, now
from worker import probe
from downloader import download_selected

CACHE=ROOT/"sources"
SOCKET=Path(os.getenv("YOINK_SOURCE_SOCKET","/run/yoink-source/catalog.sock"))

recent_imports: deque[float]=deque()

def prune():
    for meta in CACHE.glob("*.json"):
        if time.time()-meta.stat().st_mtime<3600:
            continue
        entry=json.loads(meta.read_text())
        with connect() as db:
            active=db.execute("SELECT 1 FROM jobs WHERE url=? AND state IN ('queued','running')",(entry["url"],)).fetchone()
        if not active:
            meta.unlink(missing_ok=True)
            (CACHE/entry["file"]).unlink(missing_ok=True)

def acquire(url):
    is_image=bool(title_from_url(url))
    if not (is_image or DETAIL.fullmatch(url)):
        raise ValueError()
    key=hashlib.sha256(url.encode()).hexdigest()
    meta=CACHE/(key+".json")
    media=CACHE/(key+".mp4")
    if meta.exists():
        os.utime(meta,None)
        return json.loads(meta.read_text())
    if len(list(CACHE.glob("*.json")))>=32 or shutil.disk_usage(CACHE).free<1024**3:
        raise ValueError()
    while recent_imports and time.monotonic()-recent_imports[0]>60:
        recent_imports.popleft()
    if len(recent_imports)>=10:
        raise ValueError("Source request budget reached")
    recent_imports.append(time.monotonic())
    selected=lookup_image(url) if is_image else lookup(url)
    media=CACHE/(key+"."+selected.get("ext","mp4"))
    tmp=CACHE/(key+".partial")
    try:
        if is_image:
            data=read_https(selected["url"],MAX_MEDIA,HOSTS)
            if len(data)!=selected["size"]:
                raise ValueError()
            tmp.write_bytes(data)
            with Image.open(tmp) as image:
                if image.format not in {"JPEG","PNG"} or image.size!=(selected["width"],selected["height"]) or getattr(image,"n_frames",1)!=1:
                    raise ValueError()
                image.verify()
            item=dict(url=url,file=media.name,source="commons",kind="image",title=selected["title"],width=selected["width"],height=selected["height"],duration=0,formats=["jpg","png"])
        else:
            download_selected(selected,tmp)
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
    for partial in CACHE.glob("*.partial"):
        partial.unlink()
    for media in (path for path in CACHE.iterdir() if path.suffix in {".mp4",".jpg",".png"}):
        if not media.with_suffix(".json").exists():
            media.unlink()
    SOCKET.unlink(missing_ok=True)
    with CatalogServer(str(SOCKET),Request) as server:
        os.chmod(SOCKET,0o660)
        last=0
        while True:
            server.handle_request()
            if now()-last>=60:
                prune()
                last=now()

