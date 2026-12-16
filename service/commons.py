"""Only original public-domain raster files with verified dimensions qualify."""
import json
from urllib.parse import urlencode, urlsplit, unquote
from archive import read_https, MAX_MEDIA

HOSTS=("commons.wikimedia.org","upload.wikimedia.org")
def title_from_url(url):
    parsed=urlsplit(url)
    if parsed.scheme!="https" or parsed.netloc!="commons.wikimedia.org" or parsed.query or parsed.fragment or not parsed.path.startswith("/wiki/File:"):
        return None
    title=unquote(parsed.path[6:])
    if len(title)>240 or any(ord(c)<32 or c in "|#?/" for c in title) or not title.lower().endswith((".jpg",".jpeg",".png")):
        return None
    return title

def select_image(title,record):
    pages=record.get("query",{}).get("pages",[])
    if len(pages)!=1 or pages[0].get("ns")!=6 or pages[0].get("title","").replace("_"," ")!=title.replace("_"," "):
        raise ValueError()
    info=pages[0]["imageinfo"][0]
    meta=info["extmetadata"]
    license=meta.get("LicenseShortName",{}).get("value","").strip().lower()
    if license not in {"cc0","public domain","public domain mark"} or meta.get("Restrictions",{}).get("value","").strip():
        raise ValueError()
    size=info["size"]
    if not 0<size<=MAX_MEDIA or not (0<info["width"]<=2048 and 0<info["height"]<=2048 and info["width"]*info["height"]<=2500000):
        raise ValueError()
    if info["mime"] not in {"image/jpeg","image/png"} or urlsplit(info["url"]).netloc!="upload.wikimedia.org":
        raise ValueError()
    return {"title":title[5:].replace("_"," "),"url":info["url"],"size":size,"kind":"image","width":info["width"],"height":info["height"],"ext":"png" if info["mime"]=="image/png" else "jpg"}

def lookup_image(url):
    title=title_from_url(url)
    if not title:
        raise ValueError()
    query=urlencode(dict(action="query",format="json",formatversion=2,prop="imageinfo",titles=title,iiprop="url|size|mime|extmetadata",iiextmetadatafilter="LicenseShortName|Restrictions",iiextmetadatalanguage="en"))
    record=json.loads(read_https("https://commons.wikimedia.org/w/api.php?"+query,500_000,HOSTS))
    return select_image(title,record)

