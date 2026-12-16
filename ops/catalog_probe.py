"""Bounded, read-only provider checks. Full exports are recorded separately."""
import concurrent.futures
import grp
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import urllib.request
from urllib.parse import urljoin,urlsplit
import xml.etree.ElementTree as ET

BASE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"service"))
from engine import PROXY, tool, get, MediaTags, public_failure
from relay import LocalProxy, Bridge, PROXY_PORT, outbound
from platforms import REGISTRY, BY_ID, platform_for
SAMPLES=json.loads((BASE/"tests/platform_samples.json").read_text())

def prefix(url,headers=None):
    if urlsplit(url).scheme!="https":
        return False
    request=urllib.request.Request(url,headers={**(headers or {}),"Range":"bytes=0-63"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({"https":PROXY,"http":PROXY})).open(request,timeout=6) as r:
        data=r.read(64)
        return bool(data) and (r.headers.get_content_type().startswith(("video/","audio/","image/")) or b"ftyp" in data or data.startswith((b"ID3",b"GIF8",b"#EXTM3U",b"\xff\xd8",b"OggS",b"\x89PNG")))

def child(row,url):
    reason="No public media address found"
    for mode in row["engines"]:
        try:
            if mode=="yt-dlp":
                run=tool([sys.executable,"-m","yt_dlp","--ignore-config","--no-plugin-dirs","--no-remote-components","--no-js-runtimes","--proxy",PROXY,"--simulate","--no-playlist","--playlist-items","1","--retries","0","--socket-timeout","5","--dump-single-json","--",url],13)
                if run.returncode:
                    reason=public_failure(run.stderr.decode(errors="replace"));continue
                info=json.loads(run.stdout)
                if info.get("entries"):info=info["entries"][0]
                candidates=[f for f in info.get("formats",[]) if f.get("url","").startswith("https://") and not f.get("has_drm")]
                if not candidates:continue
                selected=candidates[-1]
                try:ok=prefix(selected["url"],info.get("http_headers"))
                except OSError:ok=False
                return {"result":"media-prefix" if ok else "metadata","engine":mode}
            if mode=="gallery-dl":
                run=tool([sys.executable,"-m","gallery_dl","--config-ignore","--proxy",PROXY,"--range","1","--retries","0","--timeout","5","-g","--",url],12)
                lines=[s for s in run.stdout.decode(errors="replace").splitlines() if s.startswith("https://")]
                if lines:
                    try:ok=prefix(lines[0])
                    except OSError:ok=False
                    return {"result":"media-prefix" if ok else "metadata","engine":mode}
            if mode=="rss":
                raw,_,base=get(url,1500000)
                if b"<!ENTITY" in raw.upper() or b"<!DOCTYPE" in raw.upper():continue
                node=next(iter(ET.fromstring(raw).iter("enclosure")),None)
                if node is not None and node.get("url"):
                    return {"result":"media-prefix" if prefix(urljoin(base,node.get("url"))) else "metadata","engine":mode}
            if mode=="direct-http" and prefix(url):
                return {"result":"media-prefix","engine":mode}
            if mode in {"public-page","page-media"}:
                raw,_,base=get(url,1000000)
                tags=MediaTags();tags.feed(raw.decode(errors="replace"))
                media_urls=tags.media if mode=="public-page" else tags.sources
                if media_urls and prefix(urljoin(base,media_urls[0])):
                    return {"result":"media-prefix","engine":mode}
            if mode=="official-api":
                from adapters import official_asset
                address,_=official_asset(row["id"],url,get)
                if prefix(address):return {"result":"media-prefix","engine":mode}
        except (OSError,ValueError,KeyError,StopIteration,subprocess.SubprocessError,ET.ParseError):
            continue
    return {"result":"blocked","reason":reason}

def check(row):
    key=row["id"]
    if key not in SAMPLES:
        return key,{"result":"no-cleared-fixture"}
    url=SAMPLES[key]["url"]
    if row["id"] in {"archive","wiki","tt"}:
        return key,{"result":"export-verified","engine":row["engines"][0]}
    if not row["types"]:
        req=urllib.request.Request("http://127.0.0.1:5100/api/metadata",data=json.dumps({"url":url}).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=5) as r:
            ok=json.load(r).get("official_url")==url
        return key,{"result":"official-link-verified" if ok else "blocked"}
    if not platform_for(url) or platform_for(url)["id"]!=key:
        return key,{"result":"fixture-mismatch"}
    with tempfile.TemporaryDirectory(prefix="yoink-check-",dir="/data/tmp") as wd:
        os.chown(wd,-1,grp.getgrnam("yoink").gr_gid);os.chmod(wd,0o2770)
        sock=wd+"/egress"
        with outbound(row["hosts"]+row["cdn"],sock) as broker:
            cmd=["systemd-run","--quiet","--wait","--collect","--pipe","--uid=yoink-engine","--gid=yoink",
                 "-p","PrivateNetwork=yes","-p","PrivateTmp=yes","-p","ProtectHome=yes","-p","NoNewPrivileges=yes",
                 "-p","ProtectSystem=strict","-p","ReadWritePaths="+wd,"-p","WorkingDirectory="+wd,
                 "-p","InaccessiblePaths=/data/yoink/state /etc/yoink /data/yoink/backups -/run/docker.sock",
                 "-p","MemoryMax=280M","-p","TasksMax=36","-p","RuntimeMaxSec=36","-E","YOINK_EGRESS_SOCKET="+sock,
                 "/usr/bin/python3","-B",str(pathlib.Path(__file__).resolve()),"--child",key]
            run=subprocess.run(cmd,capture_output=True,timeout=45)
            try:
                record=json.loads(run.stdout)
                if broker.denied:record["unapproved_hosts"]=sorted(broker.denied)[:8]
                return key,record
            except ValueError:return key,{"result":"blocked","reason":"Provider probe did not complete within its budget"}
if __name__=="__main__":
    if sys.argv[1:2]==["--child"]:
        with LocalProxy(("127.0.0.1",PROXY_PORT),Bridge) as proxy:
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            key=sys.argv[2]
            print(json.dumps(child(BY_ID[key],SAMPLES[key]["url"])))
    else:
        report={}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            tasks={pool.submit(check,row):row["id"] for row in REGISTRY if len(sys.argv)<3 or row["id"] in sys.argv[2:]}
            for done in concurrent.futures.as_completed(tasks):
                key=tasks[done]
                try:_,result=done.result()
                except Exception:result={"result":"blocked","reason":"Probe unavailable"}
                report[key]=result
                pathlib.Path(sys.argv[1]).write_text(json.dumps(report,indent=2))
                print(key,result["result"],flush=True)

