import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import sys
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
if __name__=="__main__":
    unittest.main()

