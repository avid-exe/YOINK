import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import sys
import sqlite3
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import tempfile
import time
import unittest
import urllib.error
import urllib.request

BASE = Path(__file__).resolve().parents[1]

class Integration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        (root/"library").mkdir()
        self.env=dict(os.environ,YOINK_DATA=str(root),PYTHONPATH=str(BASE/"service"),PORT="15109")
        subprocess.run([sys.executable,"ops/library.py"],env=self.env,cwd=BASE,check=True)
        self.worker=self.start("worker")
        self.api=self.start("api")
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        for _ in range(80):
            try:
                self.call("health")
                break
            except OSError:
                time.sleep(.1)
        self.url="https://yoink.example/media/sticky-blob"
    def start(self,role):
        child=subprocess.Popen([sys.executable,"service/"+role+".py"],cwd=BASE,env=self.env)
        def cleanup():
            child.terminate()
            child.wait(timeout=10)
        self.addCleanup(cleanup)
        return child
    def call(self,path,body=None,client=None,method=None):
        req=urllib.request.Request("http://127.0.0.1:15109/api/"+path,data=json.dumps(body).encode() if body else None,headers={"Content-Type":"application/json"},method=method)
        with (client or self.client).open(req,timeout=4) as response:
            if path.endswith("/file"):
                return response.read()
            return json.load(response)
    def test_media_lifecycle(self):
        meta=self.call("metadata",{"url":self.url})
        self.assertEqual(meta["height"],180)
        for fmt in meta["formats"]:
            payload=dict(url=self.url,format=fmt,request=fmt+"-integration-request")
            job=self.call("jobs",payload)
            self.assertEqual(self.call("jobs",payload)["id"],job["id"])
            path="jobs/"+job["id"]
            for _ in range(80):
                if self.call(path)["state"]=="completed":
                    break
                time.sleep(.1)
            self.assertGreater(len(self.call(path+"/file")),1000)
            for suffix in ("","/file"):
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    self.call(path+suffix,client=urllib.request.build_opener())
                self.assertEqual(denied.exception.code,404)
        self.worker.terminate()
        self.worker.wait(timeout=10)
        job=self.call("jobs",dict(url=self.url,format="mp3",request="integration-cancel-001"))
        self.assertEqual(self.call("jobs/"+job["id"],method="DELETE")["state"],"cancelled")
        with self.assertRaises(urllib.error.HTTPError) as blocked:
            self.call("metadata",{"url":"http://localhost/test"})
        self.assertEqual(blocked.exception.code,422)
    def test_recovery_and_retention(self):
        self.worker.terminate()
        self.worker.wait(timeout=10)
        self.call("metadata",{"url":self.url})
        job=self.call("jobs",dict(url=self.url,format="mp3",request="integration-restart-job"))
        jid=job["id"]
        root=Path(self.temp.name)
        with sqlite3.connect(root/"state/jobs.sqlite") as db:
            db.execute("UPDATE jobs SET state='running',attempts=1 WHERE id=?",(jid,))
        partial=root/"outputs"/(jid+".partial.mp3")
        partial.write_bytes(b"interrupted")
        self.worker=self.start("worker")
        for _ in range(80):
            if self.call("jobs/"+jid)["state"]=="completed":break
            time.sleep(.1)
        self.assertFalse(partial.exists())
        self.assertGreater(len(self.call("jobs/"+jid+"/file")),1000)
        with sqlite3.connect(root/"state/jobs.sqlite") as db:
            self.assertEqual(db.execute("SELECT attempts FROM jobs WHERE id=?",(jid,)).fetchone()[0],2)
            db.execute("UPDATE jobs SET updated=? WHERE id=?",(int(time.time())-1801,jid))
        for _ in range(30):
            if self.call("jobs/"+jid)["state"]=="expired":break
            time.sleep(.1)
        self.assertFalse((root/"outputs"/(jid+".mp3")).exists())
        with self.assertRaises(urllib.error.HTTPError):
            self.call("jobs/"+jid+"/file")

    def test_downloader_on_owned_fixture(self):
        library=Path(self.temp.name)/"library"
        asset=next(library.glob("*.mp4"))
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=library))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            copy=Path(self.temp.name)/"download.mp4"
            url="http://127.0.0.1:"+str(server.server_port)+"/"+asset.name
            subprocess.run(["yt-dlp","--ignore-config","--no-cache-dir","--no-playlist","--no-progress","--quiet","--max-filesize","1M","-o",str(copy),"--",url],check=True,timeout=30)
            self.assertEqual(asset.read_bytes(),copy.read_bytes())
        finally:
            server.shutdown()
            server.server_close()

if __name__=="__main__":
    unittest.main()

