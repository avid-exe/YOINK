import json
from pathlib import Path
from urllib.parse import urlsplit

REGISTRY=json.loads((Path(__file__).resolve().parents[1]/"web/platforms.json").read_text(encoding="utf8"))
BY_ID={row["id"]:row for row in REGISTRY}

def matches(host,domain):
    return host==domain or host.endswith("."+domain)

def platform_for(url):
    if not isinstance(url,str) or len(url)>2048 or any(ord(c)<33 for c in url):
        return None
    try:
        parsed=urlsplit(url)
        host=parsed.hostname or ""
        if parsed.scheme!="https" or parsed.username or parsed.password or parsed.port not in (443,None) or "\\" in url:
            return None
    except ValueError:
        return None
    if parsed.path.lower().endswith((".rss",".xml")) and any(matches(host,d) for d in BY_ID["rss"]["hosts"]):
        return BY_ID["rss"]
    candidates=[(len(d),r) for r in REGISTRY for d in r["hosts"] if matches(host,d)]
    return max(candidates,key=lambda x:x[0])[1] if candidates else None

class SourceError(ValueError):
    """A public, fixed message suitable for display to a visitor."""

