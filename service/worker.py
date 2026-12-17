"""One offline conversion at a time. flock fences worker restarts."""
import fcntl
import json
import os
import shutil
import signal
import subprocess
import time
from contextlib import closing
from PIL import Image
from sources import find
from store import LIMIT, MEDIA, OUTPUT, ROOT, TTL, connect, initialize, now

stopping = False
def stop(*_):
    global stopping
    stopping = True

def beat(db):
    db.execute("INSERT INTO heartbeat VALUES(1,?) ON CONFLICT(id) DO UPDATE SET seen=excluded.seen WHERE heartbeat.seen < excluded.seen-4",(now(),))

def probe(path):
    if path.suffix==".partial":
        with path.open("rb") as media:
            data=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","pipe","-f","mov","-show_format","-show_streams","-of","json","pipe:0"],stdin=media,timeout=10,stderr=subprocess.DEVNULL))
    else:
        data=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-show_format","-show_streams","-of","json",str(path)],timeout=15))
    duration=float(data["format"]["duration"])
    if not 0 < duration <= 900 or path.stat().st_size > LIMIT:
        raise ValueError("media limits")
    if any(max(s.get("height",0),s.get("width",0))>1920 or min(s.get("height",0),s.get("width",0))>1080 for s in data["streams"]):
        raise ValueError("resolution limit")
    return data

def convert(db,row):
    item=find(row["url"])
    src=(ROOT/"sources" if item.get("source") in {"archive","commons","platform"} else MEDIA)/item["file"]
    fmt=row["format"]
    dest=OUTPUT/(row["id"]+"."+fmt)
    temp=OUTPUT/(row["id"]+".partial."+fmt)
    args=["ffmpeg","-nostdin","-v","error","-y","-protocol_whitelist","file,pipe","-threads","2","-f","mov","-i",str(src)]
    duration=(row["end"] if row["end"] is not None else item["duration"])-row["start"]
    trimmed=bool(row["start"] or row["end"] is not None)
    if trimmed:
        args+=["-ss",str(row["start"]),"-t",str(duration)]
    if fmt=="mp4":
        args+=["-map","0:v:0","-map","0:a:0?"]
        if row["height"] or trimmed:
            if row["height"]:
                args+=["-vf","scale=-2:"+str(row["height"])]
            args+=["-c:v","libx264","-preset","veryfast","-crf","24","-c:a","aac"]
        else:
            args+=["-c","copy"]
            if item.get("video_codec")=="hevc":args+=["-tag:v","hvc1"]
    elif fmt=="mp3":
        args+=["-map","0:a:0","-vn","-c:a","libmp3lame","-b:a","128k"]
    args+=["-progress","pipe:1","-nostats","-map_metadata","-1","-threads","2","-fs",str(LIMIT),str(temp)]
    start=time.monotonic()
    try:
        if item.get("kind")=="image":
            with Image.open(src) as image:
                if image.size!=(item["width"],item["height"]):
                    raise ValueError("Image dimensions changed")
                if item.get("original_format")==fmt:
                    shutil.copyfile(src,temp)
                else:
                    pixels=image.convert("RGB" if fmt=="jpg" else "RGBA")
                    pixels.save(temp,"JPEG" if fmt=="jpg" else "PNG")
            if temp.stat().st_size>LIMIT:
                raise ValueError("Export exceeds the download limit")
            with Image.open(temp) as check:
                check.verify()
        else:
            run_ffmpeg(db,row,duration,args,temp,start)
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT state FROM jobs WHERE id=?",(row["id"],)).fetchone()[0]=="running":
            os.replace(temp,dest)
            db.execute("UPDATE jobs SET state='completed',progress=100,output_bytes=?,updated=? WHERE id=?",(dest.stat().st_size,now(),row["id"]))
        db.commit()
    finally:
        temp.unlink(missing_ok=True)

def run_ffmpeg(db,row,duration,args,temp,start):
    with subprocess.Popen(args,stdout=subprocess.PIPE) as child:
        os.set_blocking(child.stdout.fileno(),False)
        buffered=b""
        try:
            while child.poll() is None:
                buffered+=child.stdout.read() or b""
                while b"\n" in buffered:
                    line,buffered=buffered.split(b"\n",1)
                    if line.startswith(b"out_time_us=") and line[12:].isdigit():
                        elapsed=int(line[12:])/1_000_000
                        db.execute("UPDATE jobs SET progress=? WHERE id=?",(min(99,int(100*elapsed/duration)),row["id"]))
                beat(db)
                if stopping or time.monotonic()-start>180 or db.execute("SELECT state FROM jobs WHERE id=?",(row["id"],)).fetchone()[0]!="running":
                    raise InterruptedError()
                time.sleep(.25)
            if child.returncode:
                raise ValueError("conversion failed")
        finally:
            if child.poll() is None:
                child.kill()
    result=probe(temp)
    if abs(float(result["format"]["duration"])-duration) > .4:
        raise ValueError("truncated")

def run():
    initialize()
    with (ROOT/"state/worker.lock").open("a") as lock, closing(connect()) as db:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db.execute("UPDATE jobs SET state=CASE WHEN attempts<3 THEN 'queued' ELSE 'failed' END WHERE state='running'")
        for path in OUTPUT.iterdir():
            jid=path.name.split(".")[0]
            if not db.execute("SELECT 1 FROM jobs WHERE id=? AND state='completed'",(jid,)).fetchone():
                path.unlink()
        while not stopping:
            beat(db)
            for row in db.execute("SELECT * FROM jobs WHERE state='completed' AND updated<=?",(now()-TTL,)).fetchall():
                (OUTPUT/(row["id"]+"."+row["format"])).unlink(missing_ok=True)
                db.execute("UPDATE jobs SET state='expired' WHERE id=?",(row["id"],))
            db.execute("DELETE FROM jobs WHERE state IN ('expired','failed','cancelled') AND updated<?",(now()-86400,))
            row=db.execute("UPDATE jobs SET state='running',attempts=attempts+1,progress=0,updated=? WHERE id=(SELECT id FROM jobs WHERE state='queued' ORDER BY created LIMIT 1) RETURNING *",(now(),)).fetchone()
            if not row:
                time.sleep(.5)
                continue
            try:
                convert(db,row)
            except Exception:
                db.rollback()
                db.execute("UPDATE jobs SET state=?,updated=? WHERE id=? AND state='running'",("queued" if stopping and row["attempts"]<3 else "failed",now(),row["id"]))

if __name__=="__main__":
    signal.signal(signal.SIGTERM,stop)
    run()

