"""Run pinned extraction tools in a network-isolated service with per-job HTTPS egress."""
import json
import os
import re
import shutil
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from PIL import Image
from platforms import SourceError,platform_for
from relay import LocalProxy,Bridge,PROXY_PORT
from store import ROOT,LIMIT

WORK=ROOT/"incoming"
PROXY="http://127.0.0.1:"+str(PROXY_PORT)
ENGINE_SOCKET="/run/yoink-engine/jobs.sock"
TOOLS="/data/yoink/tools/yt-2026.12.12.whl:/data/yoink/tools/gallery-1.32.22.whl"

def tool(args,seconds):
    env={**os.environ,"PYTHONPATH":TOOLS,"http_proxy":PROXY,"https_proxy":PROXY,"no_proxy":"","NO_PROXY":"","HOME":os.getcwd(),"XDG_CACHE_HOME":os.getcwd()}
    return subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=seconds,check=False)

def public_failure(message):
    message=message.lower()
    if any(s in message for s in ("login","sign in","log in","cookies","private","not a bot","challenge","captcha")):
        return "The provider requires sign-in or blocks automated access from this server."
    if any(s in message for s in ("not available","unavailable","removed","not found","not exist","404")):
        return "The provider says this post is unavailable."
    if "403" in message or "429" in message:
        return "The provider declined this server’s download request."
    return "The provider did not offer an eligible public media file for this link."

def video(url,row,folder):
    bounds=f"[filesize<=?{LIMIT}]"
    fmt=f"bv*{bounds}+ba{bounds}/b{bounds}/ba{bounds}"
    args=[sys.executable,"-m","yt_dlp","--ignore-config","--no-plugin-dirs","--no-js-runtimes","--no-remote-components",
          "--proxy",PROXY,"--no-playlist","--playlist-items","1","--no-cache-dir","--no-progress","--no-warnings",
          "--socket-timeout","8","--retries","0","--fragment-retries","0","--abort-on-unavailable-fragments",
          "--concurrent-fragments","1","--max-filesize",str(LIMIT),"--match-filter","!is_live & duration <=? 900 & availability =? public",
          "--downloader","native","-f",fmt,"-S","res:1080,fps,br,vcodec,acodec","--no-simulate","--print","after_move:%(.{title,description,uploader,uploader_id,format_note})j",
          "-o",str(folder/"input.%(ext)s"),"--",url]
    if row["id"]=="tt":
        args=[sys.executable,str(Path(__file__).with_name("tiktok_source.py")),url,str(folder),PROXY]
    if row["id"]=="ig":
        hd=tool([sys.executable,str(Path(__file__).with_name("instagram_source.py")),url,str(folder),PROXY],55)
        if hd.returncode==0:
            run=hd
        else:
            run=tool(args,30)
    else:
        run=tool(args,55)

    files=[p for p in folder.glob("input.*") if p.suffix.lower() in {".mp4",".m4a",".mp3",".webm",".mkv",".mov",".ogg",".opus",".flac",".wav",".aac",".m4v",".m4b"}]
    if run.returncode or len(files)!=1:
        raise SourceError(public_failure(run.stderr.decode(errors="replace")))
    meta=json.loads(run.stdout.decode(errors="replace").strip().splitlines()[-1])
    creator=(meta.get("uploader") if row["id"]=="tt" else meta.get("uploader_id")) or meta.get("uploader")
    if creator and row["id"] in {"tt","ig"}:
        creator="@"+str(creator).lstrip("@")
    return files[0],{"title":str(meta.get("description") or meta.get("title") or row["name"]).splitlines()[0][:180],"creator":str(creator or "")[:100]}

def get(url,limit):
    if urlsplit(url).scheme!="https":
        raise SourceError("The provider only offered an insecure media address.")
    client=urllib.request.build_opener(urllib.request.ProxyHandler({"https":PROXY,"http":PROXY}))
    with client.open(urllib.request.Request(url,headers={"User-Agent":"YOINK/1.0","Accept-Encoding":"identity"}),timeout=12) as response:
        if int(response.headers.get("Content-Length","0"))>limit:
            raise SourceError("The source exceeds the download size limit.")
        data=response.read(limit+1)
        if len(data)>limit:
            raise SourceError("The source exceeds the size limit.")
        return data,response.headers.get_content_type(),response.geturl()

def media(url,folder,title):
    data,kind,_=get(url,LIMIT)
    if kind.startswith(("text/","application/json")):
        raise SourceError("The source returned a page instead of media.")
    path=folder/"download"
    path.write_bytes(data)
    return path,title

class MediaTags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.media=[]
        self.sources=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in {"audio","video","source"} and a.get("src"):
            self.sources.append(a["src"])
        if tag=="a" and "download" in a and a.get("href"):
            self.sources.append(a["href"])
        if tag=="meta" and a.get("property") in {"og:video","og:video:secure_url","og:audio","og:audio:secure_url"} and a.get("content"):
            self.sources.append(a["content"])
        if tag=="meta" and a.get("property") in {"og:video:secure_url","og:video","og:image"} and a.get("content"):
            self.media.append(a["content"])

def enclosure(url):
    if urlsplit(url).scheme!="https":
        raise SourceError("A secure feed URL is required.")
    client=urllib.request.build_opener(urllib.request.ProxyHandler({"https":PROXY,"http":PROXY}))
    parser=ET.XMLPullParser(events=("end",))
    with client.open(urllib.request.Request(url,headers={"Accept-Encoding":"identity"}),timeout=10) as response:
        prefix=b""
        for _ in range(96):
            chunk=response.read(16384)
            if not chunk:break
            scan=(prefix+chunk).upper()
            if b"<!DOCTYPE" in scan or b"<!ENTITY" in scan:raise ValueError()
            prefix=chunk[-16:]
            parser.feed(chunk)
            for _,entry in parser.read_events():
                if entry.tag not in ("item","{http://www.w3.org/2005/Atom}entry"):continue
                for child in entry:
                    if child.tag=="enclosure" or child.get("rel")=="enclosure":
                        target=child.get("url") or child.get("href")
                        if target:return urljoin(response.geturl(),target),entry.findtext("title") or "Podcast episode"
                entry.clear()
    raise ValueError("No public enclosure")

def adapter(mode,url,row,folder):
    if mode=="official-api":
        from adapters import official_asset
        address,title=official_asset(row["id"],url,get)
        return media(address,folder,title)
    if mode=="yt-dlp":
        return video(url,row,folder)
    if mode=="gallery-dl":
        run=tool([sys.executable,"-m","gallery_dl","--config-ignore","--proxy",PROXY,"--range","1","--retries","0","--http-timeout","8","-g","--",url],18)
        for line in run.stdout.decode(errors="replace").splitlines():
            if line.startswith("https://"):
                return media(line,folder,row["name"])
        raise SourceError(public_failure(run.stderr.decode(errors="replace")))
    if mode=="rss":
        address,title=enclosure(url)
        return media(address,folder,title)
    if mode in {"public-page","page-media"}:
        raw,_,base=get(url,1_000_000)
        tags=MediaTags()
        tags.feed(raw.decode(errors="replace"))
        urls=tags.media if mode=="public-page" else tags.sources
        for source in urls[:3]:
            try:return media(urljoin(base,source),folder,row["name"])
            except (SourceError,OSError):continue
    if mode=="direct-http" and re.search(r"\.(?:mp4|mov|webm|m4a|mp3|ogg|wav|flac|jpe?g|png|webp|gif)$",urlsplit(url).path,re.I):
        return media(url,folder,row["name"])
    raise ValueError()

def normalize(path,title,folder,keep_image=False):
    if path.stat().st_size>LIMIT:
        raise SourceError("The source exceeds the download size limit.")
    try:
        with Image.open(path) as img:
            original={"JPEG":"jpg","PNG":"png","WEBP":"webp"}.get(img.format or "")
            if keep_image and original and not getattr(img,"is_animated",False):
                if img.width*img.height>16_000_000 or max(img.size)>8192:
                    raise SourceError("The original exceeds the image pixel limit.")
                width,height=img.size
                img.verify()
                shutil.copyfile(path,folder/("ready."+original))
                formats=[original]
                if width*height<=2_500_000 and max(width,height)<=2048:
                    formats.extend(ext for ext in ("png","jpg") if ext!=original)
                return dict(title=title,kind="image",width=width,height=height,duration=0,
                            formats=formats,original_format=original,ext=original)
            if img.width*img.height>2_500_000 or max(img.size)>2048:
                raise SourceError("The image exceeds the pixel limit.")
            if not getattr(img,"is_animated",False):
                img.convert("RGBA").save(folder/"ready.png")
                return dict(title=title,kind="image",width=img.width,height=img.height,duration=0,formats=["png","jpg"],ext="png")
    except Image.UnidentifiedImageError:
        pass
    safe=["-protocol_whitelist","file,pipe","-format_whitelist","mov,matroska,webm,mp3,ogg,flac,wav,aac,mpegts,gif"]
    run=tool(["ffprobe","-v","error",*safe,"-show_streams","-show_format","-of","json",str(path)],10)
    info=json.loads(run.stdout)
    duration=float(info.get("format",{}).get("duration",0))
    if not 0<duration<=900:
        raise SourceError("A source duration of up to 15 minutes is required.")
    video=next((s for s in info["streams"] if s["codec_type"]=="video" and not s.get("disposition",{}).get("attached_pic")),None)
    audio=next((s for s in info["streams"] if s["codec_type"]=="audio"),None)
    args=["ffmpeg","-nostdin","-v","error","-y",*safe,"-threads","2","-i",str(path),"-map_metadata","-1"]
    height=0
    if video:
        w,h=video["width"],video["height"]
        if min(w,h)<1 or w*h>3840*2160:
            raise SourceError("Unsupported source dimensions.")
        factor=min(1,1080/min(h,w),1920/max(h,w))
        width,height=max(2,int(w*factor)//2*2),max(2,int(h*factor)//2*2)
        args+=["-map","0:"+str(video["index"])]
        if video["codec_name"] in {"h264","hevc","av1","vp9"} and (width,height)==(w,h):
            args+=["-c:v","copy"]
            if video["codec_name"]=="hevc":args+=["-tag:v","hvc1"]
        else:
            args+=["-vf",f"scale={width}:{height}","-pix_fmt","yuv420p","-c:v","libx264","-preset","veryfast","-threads","2"]
    if audio:
        args+=["-map","0:"+str(audio["index"]),"-c:a","copy" if audio["codec_name"] in {"aac","mp3","alac","ac3","eac3","opus"} else "aac"]
    if not video and not audio:
        raise SourceError("No playable streams were found.")
    result=tool(args+["-movflags","+faststart","-fs",str(LIMIT),str(folder/"ready.mp4")],50)
    if result.returncode:
        raise SourceError("The provider file could not be converted.")
    from worker import probe
    checked=probe(folder/"ready.mp4")
    if abs(float(checked["format"]["duration"])-duration)>.5:
        raise SourceError("The converted file exceeds the size limit.")
    streams={stream["codec_type"]:stream for stream in checked["streams"]}
    v=streams.get("video",{})
    a=streams.get("audio",{})
    return dict(title=title[:180],kind="video" if video else "audio",width=v.get("width",0),height=v.get("height",0),
                video_codec=v.get("codec_name"),video_bitrate=v.get("bit_rate"),audio_codec=a.get("codec_name"),
                audio_bitrate=a.get("bit_rate"),fps=v.get("avg_frame_rate"),duration=duration,
                formats=(["mp4"] if video else [])+(["mp3"] if audio else []),ext="mp4")

def perform(request):
    url=request["url"]
    row=platform_for(url)
    if not row or not row["types"] or row["id"] in {"archive","wiki"}:
        raise SourceError("This platform provides official links only.")
    folder=Path.cwd()
    reason=None
    modes=list(row["engines"])
    if "direct-http" in modes and re.search(r"\.(?:mp4|mov|m4a|mp3|ogg|wav|flac|webm|jpe?g|png|webp|gif)$",urlsplit(url).path,re.I):
        modes.remove("direct-http")
        modes.insert(0,"direct-http")
    for mode in modes:
        try:
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                path,title=adapter(mode,url,row,Path(tmp))
                meta=title if isinstance(title,dict) else {"title":title or row["name"]}
                result=normalize(path,meta["title"],folder,keep_image=row["id"]=="pn")
                result["source_bytes"]=(folder/("ready."+result["ext"])).stat().st_size
                return dict(result,engine=mode,creator=meta.get("creator",""),revision=5 if row["id"] in {"pn","ig"} else 4)
        except SourceError as error:
            if "sign-in" in str(error):
                raise
            reason=reason or str(error)
        except (OSError,ValueError,subprocess.SubprocessError,ET.ParseError):
            pass
    raise SourceError(reason or "No supported public media was found at this address.")

class EngineRequest(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            request=json.loads(self.rfile.readline(4096))
            key=request["key"]
            if not re.fullmatch("[a-f0-9]{64}",key):
                raise ValueError()
            # Single service consumer. Only remove this service's previous staging directories.
            for old in WORK.iterdir():
                if old.is_dir() and re.fullmatch("[a-f0-9]{64}",old.name):
                    shutil.rmtree(old)
            folder=WORK/key
            folder.mkdir(mode=0o750)
            child=subprocess.Popen([sys.executable,"-B",str(Path(__file__).resolve()),"extract"],cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
            try:
                result,_=child.communicate(json.dumps(request).encode(),timeout=105)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid,signal.SIGKILL)
                child.wait()
                result=b'{"error":"The provider timed out while preparing the file."}'
            self.wfile.write(result or b'{"error":"Media preparation failed."}')
        except (ValueError,OSError,KeyError):
            return

if __name__=="__main__":
    if sys.argv[1:]==["extract"]:
        try:
            print(json.dumps(perform(json.load(sys.stdin))))
        except SourceError as error:
            print(json.dumps({"error":str(error)}))
    else:
        Path(ENGINE_SOCKET).unlink(missing_ok=True)
        with LocalProxy(("127.0.0.1",PROXY_PORT),Bridge) as proxy,socketserver.UnixStreamServer(ENGINE_SOCKET,EngineRequest) as server:
            os.chmod(ENGINE_SOCKET,0o660)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            server.serve_forever()

