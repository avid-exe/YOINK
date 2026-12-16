"""TLS-only egress for an extractor in a separate network namespace."""
import ipaddress
import os
import re
import select
import socket
import socketserver
import threading
import time
from contextlib import contextmanager
from platforms import matches

SOCKET=os.environ.get("YOINK_EGRESS_SOCKET","/run/yoink-source/egress.sock")
PROXY_PORT=18971

def exchange(left,right,deadline,charge):
    while time.monotonic()<deadline:
        readable,_,_=select.select([left,right],[],[],1)
        for origin in readable:
            data=origin.recv(65536)
            if not data or not charge(len(data)):
                return
            (right if origin is left else left).sendall(data)

def public_address(host):
    results=socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)
    ips=[ipaddress.ip_address(entry[4][0]) for entry in results]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("Private destination")
    return str(ips[0])

class Egress(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        try:
            first=self.rfile.readline(1024).decode("ascii")
            match=re.fullmatch(r"CONNECT ([A-Za-z0-9.-]+):443 HTTP/1\.[01]\r\n",first)
            if not match or not any(matches(match[1].lower(),host) for host in self.server.domains):
                if match and len(self.server.denied)<12:self.server.denied.add(match[1].lower())
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                return
            for _ in range(32):
                if self.rfile.readline(4096)==b"\r\n":
                    break
            else:
                return
            if not self.server.charge(65536):
                return
            ip=public_address(match[1])
            with socket.create_connection((ip,443),4) as upstream:
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                exchange(self.request,upstream,self.server.deadline,self.server.charge)
        except (OSError,ValueError):
            return

class Broker(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def charge(self,size):
        with self.lock:
            self.remaining-=size
            return self.remaining>=0 and time.monotonic()<self.deadline

@contextmanager
def outbound(domains,path=SOCKET):
    if os.path.exists(path):
        os.unlink(path)
    with Broker(path,Egress) as server:
        os.chmod(path,0o660)
        server.denied=set()
        server.domains=domains
        server.deadline=time.monotonic()+110
        server.lock=threading.Lock()
        server.remaining=90*1024*1024
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            yield server
        finally:
            server.deadline=0
            server.shutdown()

class Bridge(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.socket(socket.AF_UNIX) as peer:
                peer.connect(SOCKET)
                exchange(self.request,peer,time.monotonic()+110,lambda _:True)
        except OSError:
            pass

class LocalProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True

