"""Lookup locally approved or independently verified media."""
import hashlib
import json
import socket
from commons import title_from_url
from archive import DETAIL
from store import ROOT, catalog

def find(url,fetch=False):
    if not isinstance(url,str) or len(url)>2048:
        return None
    item=catalog().get(url)
    if item or not (DETAIL.fullmatch(url) or title_from_url(url)):
        return item
    if not fetch:
        file=ROOT/"sources"/(hashlib.sha256(url.encode()).hexdigest()+".json")
        return json.loads(file.read_text()) if file.exists() else None
    with socket.socket(socket.AF_UNIX) as peer:
        peer.settimeout(17)
        peer.connect("/run/yoink-source/catalog.sock")
        peer.sendall((url+"\n").encode())
        with peer.makefile("rb") as stream:
            return json.loads(stream.read(8192)) or None

