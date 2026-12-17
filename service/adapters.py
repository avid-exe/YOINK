"""Public endpoints that publish downloadable attachments or media renditions."""
import json
import re
import time
from platforms import SourceError
from store import LIMIT
from urllib.parse import quote,urlsplit,parse_qs

def official_asset(provider,url,fetch):
    page=urlsplit(url)
    origin="https://"+page.netloc
    def api(endpoint):
        payload,_,_=fetch(endpoint,1_500_000)
        return json.loads(payload)
    if provider=="applepod":
        episode=parse_qs(page.query).get("i",[None])[0]
        if episode and episode.isdigit():
            data=api("https://itunes.apple.com/lookup?id="+episode+"&entity=podcastEpisode")
            for item in data.get("results",[]):
                if str(item.get("trackId"))==episode and item.get("episodeUrl"):
                    return item["episodeUrl"],item.get("trackName","Podcast episode")
    if provider=="streamtape":
        match=re.match(r"/(?:v|e)/([A-Za-z0-9]+)",page.path)
        if match:
            base="https://api.streamtape.com/file/"
            ticket=api(base+"dlticket?file="+match[1]).get("result") or {}
            if not ticket.get("ticket") or ticket.get("captcha_url"):
                raise SourceError("Streamtape did not issue a public download ticket.")
            wait=int(ticket.get("wait_time",0))
            if not 0<=wait<=20:raise SourceError("The provider requested a longer ticket wait.")
            time.sleep(wait)
            reply=api(base+"dl?file="+match[1]+"&ticket="+quote(ticket["ticket"],safe=""))
            asset=reply.get("result") or {}
            if reply.get("status")==200 and asset.get("url"):return asset["url"],asset.get("name") or "Streamtape video"
    if provider=="drive":
        match=re.match(r"/file/d/([a-zA-Z0-9_-]+)(?:/|$)",page.path)
        if match:
            return "https://drive.google.com/uc?export=download&id="+match[1],"Google Drive file"
    if provider=="mast":
        post=re.search(r"/(?:statuses/)?([0-9]+)/*$",page.path)
        if post:
            data=api(origin+"/api/v1/statuses/"+post[1])
            if data.get("visibility")=="public" and not data.get("sensitive"):
                for asset in data.get("media_attachments",[]):
                    if asset.get("type") in {"video","gifv","audio","image"} and asset.get("url"):
                        return asset["url"],asset.get("description") or "Mastodon attachment"
    if provider=="blue":
        post=re.fullmatch(r"/profile/([\w.:-]+)/post/([a-z0-9]+)/*",page.path)
        if post:
            did=post[1]
            api_base="https://public.api.bsky.app/xrpc/"
            if not did.startswith("did:"):
                did=api(api_base+"com.atproto.identity.resolveHandle?handle="+quote(did))["did"]
            record=api(api_base+"app.bsky.feed.getPostThread?depth=0&uri="+quote("at://"+did+"/app.bsky.feed.post/"+post[2],safe=""))["thread"]["post"]
            image=next(iter(record.get("embed",{}).get("images",[])),None)
            if image:return image["fullsize"],image.get("alt") or "Bluesky image"
    if provider=="pixel":
        match=re.fullmatch(r"/u/([A-Za-z0-9]{5,24})/?",page.path)
        if match:
            address="https://pixeldrain.com/api/file/"+match[1]
            record=api(address+"/info")
            if record.get("availability","") in ("available","") and not record.get("download_blocked") and str(record.get("mime_type","")).startswith(("video/","audio/","image/")):
                return address,record.get("name") or "Pixeldrain media"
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

