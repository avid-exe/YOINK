"""Resolve a single publicly licensed Internet Archive MP4. All requests are pinned HTTPS."""
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.parse import quote, urljoin, urlsplit

MAX_MEDIA = 3_500_000
DETAIL = re.compile(r"https://archive\.org/details/([A-Za-z0-9_-]{1,100})/?\Z")
LICENSE = re.compile(r"https?://creativecommons\.org/(?:publicdomain/(?:zero|mark)/1\.0|licenses/(?:by|by-sa)/[1-4]\.0)/?\Z")

class PinnedConnection(http.client.HTTPSConnection):
    def connect(self):
        answers=socket.getaddrinfo(self.host,443,type=socket.SOCK_STREAM,family=socket.AF_INET)
        if not answers or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in answers):
            raise ValueError("Destination unavailable")
        raw=socket.create_connection(answers[0][4],timeout=self.timeout)
        try:
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise

def read_https(url,limit,hosts=None):
    deadline=time.monotonic()+15
    for _ in range(4):
        parsed=urlsplit(url)
        host=parsed.hostname or ""
        permitted=any(host==entry or (entry.startswith("*.") and host.endswith(entry[1:])) for entry in hosts) if hosts else host=="archive.org" or re.fullmatch(r"[a-z0-9.-]+\.archive\.org",host)
        if parsed.scheme!="https" or parsed.username or parsed.password or parsed.port not in (None,443) or not permitted:
            raise ValueError("Invalid source")
        conn=PinnedConnection(host,timeout=5,context=ssl.create_default_context())
        try:
            path=parsed.path+("?"+parsed.query if parsed.query else "")
            conn.request("GET",path,headers={"Accept-Encoding":"identity","User-Agent":"YOINK/1.0 (https://github.com/avid-exe/YOINK)"})
            res=conn.getresponse()
            if res.status in (301,302,303,307,308):
                url=urljoin(url,res.getheader("Location",""))
                continue
            if res.status!=200 or int(res.getheader("Content-Length","0"))>limit:
                raise ValueError("Source unavailable")
            content=bytearray()
            while len(content)<=limit and time.monotonic()<deadline:
                chunk=res.read1(min(65536,limit+1-len(content)))
                if not chunk:
                    return content
                content.extend(chunk)
            raise ValueError("Source exceeded its budget")
        finally:
            conn.close()
    raise ValueError("Redirect limit reached")

def select_item(identifier,record):
    meta=record.get("metadata",{})
    license=meta.get("licenseurl","")
    if meta.get("identifier")!=identifier or meta.get("mediatype")!="movies" or meta.get("access-restricted-item") or record.get("is_dark") or not isinstance(license,str) or not LICENSE.fullmatch(license):
        raise ValueError("A public item with a supported license is required")
    # Only public-domain entries qualify for a stand-alone converted file.
    if "/publicdomain/" not in license:
        raise ValueError("An attribution-preserving export is required")
    candidates=[]
    for file in record.get("files",[]):
        name=file.get("name","")
        if not isinstance(name,str) or not re.fullmatch(r"[\w ().-]{1,180}\.mp4",name,re.I) or file.get("private"):
            continue
        try:
            size=int(file["size"])
            if not 0<size<=MAX_MEDIA:
                continue
        except (ValueError,TypeError,KeyError):
            continue
        candidates.append((size,name))
    if not candidates:
        raise ValueError("No eligible MP4")
    size,name=max(candidates)
    return {"title":str(meta.get("title") or identifier)[:180],"size":size,"url":"https://archive.org/download/"+identifier+"/"+quote(name,safe="")}

def lookup(url):
    match=DETAIL.fullmatch(url)
    if not match:
        raise ValueError("Unsupported item URL")
    return select_item(match[1],json.loads(read_https("https://archive.org/metadata/"+match[1],1_000_000)))

