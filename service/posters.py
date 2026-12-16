"""Small preview images derived from validated local media."""
import base64
import fcntl
import io
import json
import os
import subprocess
from PIL import Image, ImageOps
from store import MEDIA

def make_poster(path,item):
    if item.get("kind")=="audio":
        return None
    try:
        if item.get("kind")=="image":
            with Image.open(path) as picture:
                thumb=ImageOps.exif_transpose(picture)
                thumb.thumbnail((320,240))
                output=io.BytesIO()
                thumb.convert("RGB").save(output,"JPEG",quality=76)
                data=output.getvalue()
        else:
            at=min(3.0,float(item.get("duration",0))*.12)
            cmd=["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
                 "-threads","1","-f","mov","-ss",str(at),"-i",str(path),
                 "-map","0:v:0","-frames:v","1","-an","-sn","-vf","scale=320:240:force_original_aspect_ratio=decrease",
                 "-c:v","mjpeg","-threads","1","-q:v","5","-f","image2pipe","pipe:1"]
            data=subprocess.check_output(cmd,stderr=subprocess.DEVNULL,timeout=8)
        if data.startswith(b"\xff\xd8") and len(data)<=48000:
            return "data:image/jpeg;base64,"+base64.b64encode(data).decode("ascii")
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return None

def add_poster(folder,item):
    if item.get("kind")!="audio" and not item.get("poster"):
        poster=make_poster(folder/item["file"],item)
        if poster:
            item["poster"]=poster
            return True
    return False

if __name__=="__main__":
    manifest=MEDIA/"catalog.json"
    with (MEDIA/"catalog.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        catalog=json.loads(manifest.read_text())
        changed=False
        for entry in catalog.values():
            changed=add_poster(MEDIA,entry) or changed
        if changed:
            update=manifest.with_suffix(".posters")
            update.write_text(json.dumps(catalog))
            os.chmod(update,0o640)
            update.replace(manifest)

