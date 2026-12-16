"""Run yt-dlp's native HTTP downloader over the same pinned transport as metadata."""
import io
from time import monotonic
from urllib.parse import urlsplit
from yt_dlp import YoutubeDL
from yt_dlp.networking import Response
from archive import read_https

class RestrictedDownloader(YoutubeDL):
    def __init__(self, destination, hosts, limit, single_file=False):
        super().__init__({
            "outtmpl":str(destination), "quiet":True, "noprogress":True,
            "noplaylist":True, "playlistend":1, "cachedir":False, "fixup":"never",
            "format":"best*" if single_file else "best[protocol=https][ext=mp4][vcodec!=none][height<=720]",
            "max_filesize":limit, "retries":0, "fragment_retries":0,
            "continuedl":False, "nopart":True, "overwrites":False,
        })
        self.domains=hosts
        self.byte_limit=limit
        self.budget=limit+3_000_000
        self.deadline=monotonic()+90
        self.requests_left=24

    def urlopen(self,req):
        if req.method!="GET" or req.data or self.requests_left<=0 or monotonic()>self.deadline:
            raise ValueError("Source request outside import policy")
        self.requests_left-=1
        payload=read_https(req.url,min(self.byte_limit,self.budget),self.domains)
        self.budget-=len(payload)
        return Response(io.BytesIO(payload),req.url,{"Content-Length":str(len(payload))})

def download_selected(selection,destination):
    with RestrictedDownloader(destination,("archive.org","*.archive.org"),selection["size"],single_file=True) as client:
        client.process_ie_result({
            "id":"approved-media","title":"Approved media","ext":"mp4","url":selection["url"],
            "protocol":"https","extractor":"approved","extractor_key":"Approved",
            "format_id":"source",
        })
    if destination.stat().st_size!=selection["size"]:
        raise ValueError("Incomplete source")

PLATFORMS={
    "www.youtube.com":("youtube.com","*.youtube.com","*.googlevideo.com","*.ytimg.com"),
    "vimeo.com":("vimeo.com","*.vimeo.com","*.vimeocdn.com"),
    "archive.org":("archive.org","*.archive.org"),
    "www.dailymotion.com":("dailymotion.com","*.dailymotion.com","*.dmcdn.net"),
}

def import_reviewed(url,destination,limit):
    host=urlsplit(url).hostname
    if host not in PLATFORMS:
        raise ValueError("Unsupported extractor")
    with RestrictedDownloader(destination,PLATFORMS[host],limit) as client:
        info=client.extract_info(url,download=False)
        if not info or info.get("_type","video")!="video" or info.get("is_live") or info.get("has_drm") or info.get("availability") not in ("public",None):
            raise ValueError("Public single videos only")
        if not 0<float(info.get("duration") or 0)<=900:
            raise ValueError("Unverified duration")
        if info.get("protocol")!="https" or not info.get("url") or info.get("requested_formats"):
            raise ValueError("A direct progressive HTTPS stream is required")
        client.process_ie_result({key:info[key] for key in ("id","title","ext","url","format_id","height","vcodec","protocol","extractor","extractor_key")})

