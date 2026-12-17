"""Select Instagram renditions using measured MP4 metadata when the page omits it."""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from store import LIMIT


def inspect_mp4(fmt, proxy):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({"https": proxy}))
    request = urllib.request.Request(fmt["url"], headers={"Range": "bytes=0-262143"})
    with client.open(request, timeout=4) as response:
        prefix = response.read(262144)
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-protocol_whitelist", "pipe", "-f", "mov",
         "-show_streams", "-of", "json", "pipe:0"],
        input=prefix, capture_output=True, timeout=3, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    return dict(fmt, width=video["width"], height=video["height"],
                vcodec=video.get("codec_name"), acodec=audio.get("codec_name","none"),
                vbr=int(video.get("bit_rate") or 0)/1000)


def select(formats, proxy):
    videos, audio = [], []
    probes = 0
    for fmt in formats:
        if fmt.get("has_drm") or fmt.get("protocol")!="https" or (fmt.get("filesize") or 0)>LIMIT:
            continue
        if fmt.get("vcodec")=="none":
            if fmt.get("acodec") not in ("none",None):
                audio.append(fmt)
            continue
        if not fmt.get("height") and probes<4:
            probes+=1
            try:
                fmt=inspect_mp4(fmt,proxy)
            except (OSError,ValueError,KeyError,StopIteration,subprocess.SubprocessError):
                continue
        w,h=fmt.get("width") or 0,fmt.get("height") or 0
        if 0<min(w,h)<=1080 and max(w,h)<=1920:
            videos.append(fmt)
    if not videos:
        raise DownloadError("No eligible HD rendition")
    if not audio and any(v.get("acodec") not in ("none",None) for v in videos):
        videos=[v for v in videos if v.get("acodec") not in ("none",None)]
    best=max(videos,key=lambda v:(v["width"]*v["height"],v.get("fps") or 0,v.get("vbr") or v.get("tbr") or 0))
    if audio and best.get("acodec") in ("none",None):
        sound=max(audio,key=lambda a:a.get("abr") or a.get("tbr") or 0)
        yield {"requested_formats":[best,sound],"format_id":best["format_id"]+"+"+sound["format_id"],
               "ext":"mp4","protocol":"https+https"}
    else:
        yield best


if __name__=="__main__":
    url,target,proxy=sys.argv[1:]
    with YoutubeDL({"format":lambda ctx:select(ctx["formats"],proxy),"proxy":proxy,
                    "outtmpl":str(Path(target)/"input.%(ext)s"),"max_filesize":LIMIT,"noplaylist":True,
                    "quiet":True,"no_warnings":True,"socket_timeout":8,"retries":0,"cachedir":False,
                    "js_runtimes":{},"remote_components":[],"noprogress":True}) as client:
        info=client.extract_info(url,download=True)
    print(json.dumps({k:info.get(k) for k in ("title","description","uploader","uploader_id")}))
