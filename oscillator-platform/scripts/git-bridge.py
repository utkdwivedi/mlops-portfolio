"""Read-only Git smart HTTP for a single temporary repo on the lab Docker bridge."""
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class Git(BaseHTTPRequestHandler):
    def serve(self):
        u=urlsplit(self.path)
        if (self.command,u.path) not in {("GET","/lab.git/info/refs"),("POST","/lab.git/git-upload-pack")}:
            self.send_error(403)
            return
        size=int(self.headers.get("Content-Length","0"))
        if not 0<=size<1048576:
            self.send_error(413)
            return
        env=dict(os.environ,GIT_PROJECT_ROOT=os.path.abspath(sys.argv[2]),GIT_HTTP_EXPORT_ALL="1",
                 REQUEST_METHOD=self.command,PATH_INFO=u.path,QUERY_STRING=u.query,
                 CONTENT_TYPE=self.headers.get("Content-Type",""),CONTENT_LENGTH=str(size))
        data=subprocess.run(["git","http-backend"],env=env,input=self.rfile.read(size),
                            stdout=subprocess.PIPE,timeout=20,check=True).stdout
        header,body=data.split(b"\r\n\r\n",1)
        self.send_response(200)
        for line in header.decode().splitlines():
            k,v=line.split(":",1)
            self.send_header(k,v.strip())
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET=do_POST=serve


ThreadingHTTPServer((sys.argv[1], 19418),Git).serve_forever()
