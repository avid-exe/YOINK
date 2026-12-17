"""Select a provider-served source rendition only for posts offering public downloads."""
import json
import sys
from pathlib import Path
from store import LIMIT
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

def select_format(context):
    formats=context["formats"]
    official=[f for f in formats if f.get("format_id") in ("download","download_addr")]
    if not official:
        raise DownloadError("The creator does not offer a public download.")
    def eligible(f):
        w,h=f.get("width") or 0,f.get("height") or 0
        return (f.get("protocol")=="https" and not f.get("has_drm") and
                f.get("vcodec") not in (None,"none") and
                0<min(w,h)<=1080 and max(w,h)<=1920 and
                (f.get("filesize") or 0)<=LIMIT and
                "watermark" not in (f.get("format_note") or "").lower())
    candidates=[f for f in formats if eligible(f)]
    duration=context.get("duration") or 0
    def quality(f):
        size=f.get("filesize") or f.get("filesize_approx") or 0
        bitrate=f.get("tbr") or (size*8/1000/duration if duration else 0)
        return (f["width"]*f["height"], f.get("source_preference") or 0,
                f.get("fps") or 0, bitrate, size, f.get("vcodec") in ("h265","hevc","av1"))
    yield max(candidates,key=quality) if candidates else official[-1]

if __name__=="__main__":
    url,target,proxy=sys.argv[1:]
    options={"format":select_format,"outtmpl":str(Path(target)/"input.%(ext)s"),
             "proxy":proxy,"quiet":True,"no_warnings":True,"noplaylist":True,
             "max_filesize":LIMIT,"socket_timeout":8,"retries":0,"cachedir":False,
             "js_runtimes":{},"remote_components":[],"fixup":"never","noprogress":True}
    with YoutubeDL(options) as client:
        info=client.extract_info(url,download=True)
    print(json.dumps({k:info.get(k) for k in ("title","description","uploader","uploader_id","format_note")}))

