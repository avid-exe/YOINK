"""Select a provider-served source rendition only for posts offering public downloads."""
import json
import sys
from pathlib import Path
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
                (f.get("filesize") or 0)<=32*1024**2 and
                "watermark" not in (f.get("format_note") or "").lower())
    candidates=[f for f in formats if eligible(f)]
    yield max(candidates,key=lambda f:(f["width"]*f["height"],f.get("vcodec")=="h264",f.get("tbr") or 0)) if candidates else official[-1]

if __name__=="__main__":
    url,target,proxy=sys.argv[1:]
    options={"format":select_format,"outtmpl":str(Path(target)/"input.%(ext)s"),
             "proxy":proxy,"quiet":True,"no_warnings":True,"noplaylist":True,
             "max_filesize":32*1024**2,"socket_timeout":8,"retries":0,"cachedir":False,
             "js_runtimes":{},"remote_components":[],"fixup":"never","noprogress":True}
    with YoutubeDL(options) as client:
        info=client.extract_info(url,download=True)
    print(json.dumps({k:info.get(k) for k in ("title","description","uploader","uploader_id","format_note")}))

