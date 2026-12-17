"""Public endpoints that publish downloadable attachments or media renditions."""
import json
import re
from store import LIMIT
from urllib.parse import urlsplit

def official_asset(provider,url,fetch):
    page=urlsplit(url)
    origin="https://"+page.netloc
    def api(endpoint):
        payload,_,_=fetch(endpoint,1_500_000)
        return json.loads(payload)
    if provider=="drive":
        match=re.match(r"/file/d/([a-zA-Z0-9_-]+)(?:/|$)",page.path)
        if match:
            return "https://drive.google.com/uc?export=download&id="+match[1],"Google Drive file"
    if provider=="peer":
        match=re.search(r"/(?:w|watch|embed)/([A-Za-z0-9-]+)/*$",page.path)
        if match:
            record=api(origin+"/api/v1/videos/"+match[1])
            if record.get("downloadEnabled") and not record.get("isLive") and (record.get("privacy") or {}).get("id")==1:
                files=[f for f in record.get("files",[]) if f.get("fileDownloadUrl") and 0<f.get("size",0)<=LIMIT and f.get("resolution",{}).get("id",9999)<=1080]
                if files:return max(files,key=lambda f:(f["resolution"]["id"],f.get("fps") or 0,f["size"]))["fileDownloadUrl"],record.get("name","PeerTube video")
    if provider=="stream":
        match=re.fullmatch(r"/(?:e/)?([a-zA-Z0-9]+)/*",page.path)
        if match:
            record=api("https://api.streamable.com/videos/"+match[1])
            for key in ("mp4","mp4-mobile"):
                file=record.get("files",{}).get(key,{})
                if file.get("url") and (file.get("size") or 0)<=LIMIT:return file["url"],record.get("title","Streamable video")
    raise ValueError("No public attachment was returned")

