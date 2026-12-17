"""Private origin. SSH clients reach loopback. Published ingress requires a gateway key."""
import hashlib
import hmac
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from platforms import platform_for
from sources import find
from threading import BoundedSemaphore
from store import OUTPUT, ROOT, TTL, connect, initialize, now, public_job

WEB = Path(__file__).resolve().parents[1] / "web"
IMPORT_SLOT = BoundedSemaphore(1)
GATEWAY = os.getenv("YOINK_GATEWAY_KEY")
class API(BaseHTTPRequestHandler):
    server_version = "YOINK"
    def log_message(self, *args):
        pass

    def reply(self, code, obj):
        payload = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.headers_common(len(payload))
        self.wfile.write(payload)

    def headers_common(self, size):
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if getattr(self, "cookie", None):
            self.send_header("Set-Cookie", self.cookie)
        self.end_headers()

    def dispatch(self):
        self.connection.settimeout(12)
        host = self.headers.get("Host", "")
        local = bool(re.fullmatch(r"(localhost|127[.]0[.]0[.]1)(:[0-9]+)?", host)) and self.client_address[0]=="127.0.0.1"
        upstream = bool(GATEWAY and hmac.compare_digest(self.headers.get("X-Yoink-Key",""), GATEWAY))
        if not local and not upstream:
            return self.reply(403, {"error":"Private deployment"})
        if self.command != "GET" and not upstream and self.headers.get("Origin") not in (None, "http://"+host):
            return self.reply(403, {"error":"Origin rejected"})
        path = urlsplit(self.path).path
        if self.command == "GET" and path in ("/", "/index.html", "/interface.js", "/background.js", "/app.js", "/results.js", "/favicon.png", "/platforms.json"):
            return self.file(WEB / ("index.html" if path=="/" else path[1:]))
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        value = cookie["yoink"].value if "yoink" in cookie else ""
        if not re.fullmatch(r"[a-f0-9]{64}", value):
            value = secrets.token_hex(32)
            self.cookie = "yoink="+value+"; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400"+("; Secure" if upstream else "")
        owner = hashlib.sha256(value.encode()).hexdigest()
        body = {}
        if self.command == "POST":
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096 or self.headers.get_content_type() != "application/json":
                return self.reply(400, {"error":"Invalid request"})
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
        with closing(connect()) as db:
            if path == "/api/health" and self.command=="GET":
                seen = db.execute("SELECT seen FROM heartbeat WHERE id=1").fetchone()
                ok = bool(seen and seen[0] >= now()-30)
                return self.reply(200 if ok else 503, {"service":"yoink","status":"ok" if ok else "starting"})
            if path in ("/api/metadata","/api/jobs") and self.command=="POST":
                url = body.get("url")
                row_platform=platform_for(url)
                if row_platform and not row_platform["types"]:
                    if path=="/api/metadata":
                        return self.reply(200,{"kind":"link","title":row_platform["name"],"official_url":url})
                    return self.reply(422,{"error":"Use the official playback link for this platform."})
                if row_platform and path == "/api/metadata":
                    if not IMPORT_SLOT.acquire(blocking=False):
                        return self.reply(429, {"error":"Another source is being checked. Try again shortly."})
                    try:
                        item = find(url,fetch=True)
                    finally:
                        IMPORT_SLOT.release()
                else:
                    item = find(url)
                if item and item.get("pending"):
                    return self.reply(202,{"pending":True})
                if item and item.get("busy"):
                    return self.reply(429,{"error":"The media importer is busy. Try again shortly."})
                if item and item.get("error"):
                    return self.reply(422,{"error":item["error"]})
                if not item:
                    return self.reply(422, {"error":"No eligible media found. Paste a public post, file or episode URL from the platform directory."})
                if path == "/api/metadata":
                    return self.reply(200,{k:item[k] for k in ("title","duration","height","width","kind","formats","source_bytes","creator","poster","original_format","video_codec","video_bitrate","audio_codec","audio_bitrate","fps") if k in item})
                fmt, key = body.get("format"), body.get("request")
                if fmt not in item["formats"] or not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9-]{16,64}",key):
                    raise ValueError()
                height=body.get("height",0)
                start=body.get("start",0)
                end=body.get("end")
                if type(height) is not int or (height and (fmt!="mp4" or height not in (180,360,480,720,1080) or height>=item["height"])):
                    raise ValueError()
                if type(start) not in (int,float) or not math.isfinite(start) or start<0:
                    raise ValueError()
                if end is not None and (type(end) not in (int,float) or not math.isfinite(end)):
                    raise ValueError()
                if start or end is not None:
                    if fmt not in ("mp3","mp4") or not 0<=start<(end if end is not None else item["duration"])<=item["duration"]:
                        raise ValueError()
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute("SELECT * FROM jobs WHERE owner=? AND request=?", (owner,key)).fetchone()
                if existing:
                    if existing["url"]!=url or existing["format"]!=fmt or existing["height"]!=height or existing["start"]!=start or existing["end"]!=end:
                        return self.reply(409, {"error":"Request already used"})
                    return self.reply(200,public_job(existing))
                if db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0]>=8 or db.execute("SELECT count(*) FROM jobs WHERE created>?",(now()-300,)).fetchone()[0]>=40 or shutil.disk_usage(ROOT).free < 1024**3:
                    return self.reply(429,{"error":"Capacity is full. Try again shortly."})
                jid=secrets.token_hex(16)
                db.execute("INSERT INTO jobs(id,owner,request,url,format,state,created,updated,height,start,end) VALUES(?,?,?,?,?,'queued',?,?,?,?,?)",(jid,owner,key,url,fmt,now(),now(),height,start,end))
                db.commit()
                return self.reply(202,{"id":jid,"state":"queued","format":fmt,"progress":0})
            match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})(/file)?",path)
            if match:
                row=db.execute("SELECT * FROM jobs WHERE id=? AND owner=?",(match[1],owner)).fetchone()
                if row and self.command=="GET" and not match[2]:
                    status=public_job(row)
                    if row["state"]=="completed":
                        item=find(row["url"]) or {}
                        status.update({k:item[k] for k in ("poster","creator") if item.get(k)})
                    return self.reply(200,status)
                if row and self.command=="DELETE" and not match[2]:
                    db.execute("UPDATE jobs SET state='cancelled',updated=? WHERE id=? AND state IN ('queued','running')",(now(),match[1]))
                    return self.reply(200,public_job(db.execute("SELECT * FROM jobs WHERE id=?",(match[1],)).fetchone()))
                if row and self.command=="GET" and match[2] and row["state"]=="completed" and row["updated"]+TTL>now():
                    return self.file(OUTPUT/(row["id"]+"."+row["format"]), "yoink."+row["format"])
        return self.reply(404,{"error":"Unavailable or expired"})

    def file(self,path,name=None):
        if not path.is_file() or path.is_symlink():
            return self.reply(404,{"error":"File unavailable"})
        with path.open("rb") as src:
            size=os.fstat(src.fileno()).st_size
            start,end=0,size-1
            requested=self.headers.get("Range") if name else None
            if requested:
                span=re.fullmatch(r"bytes=([0-9]{1,10})-([0-9]{1,10})",requested)
                if not span or not 0<=int(span[1])<=int(span[2])<size or int(span[2])-int(span[1])>=3*1024*1024:
                    return self.reply(416,{"error":"Invalid download range"})
                start,end=int(span[1]),int(span[2])
            self.send_response(206 if requested else 200)
            if name:
                self.send_header("Accept-Ranges","bytes")
            if requested:
                self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
            self.send_header("Content-Type",mimetypes.guess_type(path)[0] or "application/octet-stream")
            if name:
                self.send_header("Content-Disposition",'attachment; filename="'+name+'"')
            self.headers_common(end-start+1)
            if requested:
                src.seek(start)
                self.wfile.write(src.read(end-start+1))
            else:
                shutil.copyfileobj(src,self.wfile)

    def handle_route(self):
        try:
            self.dispatch()
        except (ValueError,TypeError):
            self.reply(400,{"error":"Invalid request"})
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            pass
        except Exception:
            self.reply(503,{"error":"Service temporarily unavailable"})
    do_GET = do_POST = do_DELETE = handle_route

class PrivateServer(ThreadingHTTPServer):
    slots=BoundedSemaphore(24)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()

if __name__=="__main__":
    initialize()
    PrivateServer((os.getenv("YOINK_BIND","127.0.0.1"),int(os.getenv("PORT","5100"))),API).serve_forever()

