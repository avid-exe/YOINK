"""Operator-only ingestion into the offline source catalog."""
import argparse
import fcntl
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from store import LIMIT, MEDIA, SAMPLE
from worker import probe

def ingest(url,title):
    with tempfile.TemporaryDirectory(dir=MEDIA) as scratch:
        file=Path(scratch)/"clip.mp4"
        if url==SAMPLE:
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=24","-f","lavfi","-i","sine=frequency=440","-t","3","-c:v","libx264","-threads","2","-c:a","aac",str(file)],check=True)
        else:
            parsed=urlsplit(url)
            if parsed.scheme!="https" or parsed.username or parsed.password or parsed.hostname not in {"www.youtube.com","vimeo.com","archive.org","www.dailymotion.com"}:
                raise ValueError("Use a reviewed public HTTPS platform link")
            subprocess.run(["yt-dlp","--ignore-config","--no-playlist","--no-cache-dir","--max-filesize","32M","--match-filter","duration <= 900 & !is_live","-f","best[ext=mp4][height<=720][vcodec!=none]","--no-progress","--no-write-info-json","-o",str(file),"--",url],check=True,timeout=180)
        data=probe(file)
        video=next(s for s in data["streams"] if s["codec_type"]=="video")
        formats=["mp4"]+(["mp3"] if any(s["codec_type"]=="audio" for s in data["streams"]) else [])
        name=uuid.uuid4().hex+".mp4"
        entry=dict(file=name,title=title,height=video["height"],duration=float(data["format"]["duration"]),formats=formats)
        with (MEDIA/"catalog.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            catalog=MEDIA/"catalog.json"
            items=json.loads(catalog.read_text()) if catalog.exists() else {}
            if url in items:
                return
            os.chmod(file,0o640)
            os.replace(file,MEDIA/name)
            os.chown(MEDIA/name,-1,MEDIA.stat().st_gid)
            items[url]=entry
            updated=MEDIA/"catalog.next"
            updated.write_text(json.dumps(items))
            os.chmod(updated,0o640)
            os.chown(updated,-1,MEDIA.stat().st_gid)
            os.replace(updated,catalog)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--url",default=SAMPLE);p.add_argument("--title",default="YOINK color study")
    args=p.parse_args()
    ingest(args.url,args.title)

