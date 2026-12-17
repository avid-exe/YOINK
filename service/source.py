"""Private Unix-socket importer. Only bounded public-domain Archive MP4 files qualify."""
from collections import deque
import hashlib
import json
import os
import shutil
import socket
import socketserver
from concurrent.futures import Future,ThreadPoolExecutor
from platforms import platform_for,SourceError
from relay import outbound
import time
from pathlib import Path
from commons import HOSTS, lookup_image, title_from_url
from PIL import Image
from archive import DETAIL, MAX_MEDIA, lookup, read_https
from store import LIMIT, ROOT, connect, now
from worker import probe
from posters import add_poster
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
        item=json.loads(meta.read_text())
        if add_poster(CACHE,item):
            temporary=meta.with_suffix(".metadata")
            temporary.write_text(json.dumps(item))
            temporary.replace(meta)
        return item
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
        add_poster(CACHE,item)
        tmp.write_text(json.dumps(item))
        tmp.replace(meta)
        return item
    finally:
        tmp.unlink(missing_ok=True)

pool=ThreadPoolExecutor(max_workers=1)
pending: dict[str,Future]={}
failures={}

def import_platform(url,row,key):
    with outbound(row["hosts"]+row["cdn"]),socket.socket(socket.AF_UNIX) as peer:
        peer.settimeout(112)
        peer.connect("/run/yoink-engine/jobs.sock")
        peer.sendall((json.dumps({"url":url,"key":key})+"\n").encode())
        with peer.makefile("rb") as stream:
            result=json.loads(stream.read(8192))
    if "error" in result:
        raise SourceError(result["error"])
    ext=result.pop("ext")
    if ext not in {"png","jpg","webp","mp4"}:
        raise ValueError()
    name=key+"."+ext
    source=ROOT/"incoming"/key/("ready."+ext)
    tmp=CACHE/(key+".partial")
    try:
        if source.is_symlink() or not source.is_file() or source.stat().st_size>LIMIT:
            raise ValueError()
        shutil.copyfile(source,tmp)
        tmp.replace(CACHE/name)
        item=dict(result,url=url,file=name,source="platform")
        add_poster(CACHE,item)
        tmp.write_text(json.dumps(item))
        tmp.replace(CACHE/(key+".json"))
        return item
    finally:
        tmp.unlink(missing_ok=True)

def resolve(url):
    row=platform_for(url)
    if not row or row["id"] in {"archive","wiki"}:
        return acquire(url)
    key=hashlib.sha256(url.encode()).hexdigest()
    for job,future in list(pending.items()):
        if future.done():
            try:
                future.result()
            except Exception as error:
                failures[job]=(time.monotonic(),str(error) if isinstance(error,SourceError) else "The provider could not prepare this media.")
            del pending[job]
    for job,(when,_) in list(failures.items()):
        if time.monotonic()-when>90:
            del failures[job]
    if key in failures:
        return {"error":failures[key][1]}
    meta=CACHE/(key+".json")
    if meta.is_file():
        item=json.loads(meta.read_text())
        if item.get("revision",0)>=(5 if row["id"] in {"ig","pn"} else 4):
            if add_poster(CACHE,item):
                updated=meta.with_suffix(".metadata")
                updated.write_text(json.dumps(item))
                updated.replace(meta)
            os.utime(meta,None)
            return item
    if key in pending:
        return {"pending":True}
    while recent_imports and time.monotonic()-recent_imports[0]>60:
        recent_imports.popleft()
    if pending or len(recent_imports)>=10 or len(list(CACHE.glob("*.json")))>=32 or shutil.disk_usage(CACHE).free<1024**3:
        return {"busy":True}
    recent_imports.append(time.monotonic())
    pending[key]=pool.submit(import_platform,url,row,key)
    return {"pending":True}

class Request(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            url=self.rfile.readline(4096).decode().strip()
            data=resolve(url)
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

