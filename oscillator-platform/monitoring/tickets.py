"""Alertmanager receiver. Local issues keyed by alert identity and firing episode."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import html
import json
import sqlite3
from threading import Thread
import time

DB = "/store/issues.sqlite"


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS issues(
        id INTEGER PRIMARY KEY, fingerprint TEXT, started TEXT, title TEXT, category TEXT,
        state TEXT, value TEXT, deliveries INTEGER, updated INTEGER,
        UNIQUE(fingerprint,started))""")


def receive(db,alert):
    key=alert["fingerprint"]
    started=alert["startsAt"]
    name=alert["labels"]["alertname"]
    title=alert["annotations"]["summary"][:300]
    state=alert["status"]
    if state not in ("firing","resolved") or not key or not started:
        raise ValueError("Incomplete alert")
    category="retraining review" if name=="DampingDistributionShift" else "operations"
    db.execute("""INSERT INTO issues(fingerprint,started,title,category,state,value,deliveries,updated)
         VALUES (?,?,?,?,?,?,1,?)
         ON CONFLICT(fingerprint,started) DO UPDATE SET
         deliveries=issues.deliveries+1,
         state=CASE WHEN issues.state='resolved' THEN 'resolved' ELSE excluded.state END,
         updated=excluded.updated""",(key,started,title,category,state,
         str(alert["annotations"].get("value",""))[:60],int(time.time())))


class Server(BaseHTTPRequestHandler):
    def reply(self,status,body,kind="application/json"):
        raw=body.encode()
        self.send_response(status)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.server.server_port!=8081 or self.path!="/alerts":
            return self.reply(404,"{}")
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<262144:
                raise ValueError("Invalid length")
            payload=json.loads(self.rfile.read(length))
            with sqlite3.connect(DB) as db:
                for alert in payload["alerts"]:
                    receive(db,alert)
        except (ValueError,KeyError,TypeError,AttributeError):
            return self.reply(400,"{}")
        self.reply(200,'{"accepted":true}')

    def do_GET(self):
        if self.path=="/ready":
            return self.reply(200,"{}")
        if self.path not in ("/","/issues"):
            return self.reply(404,"{}")
        with sqlite3.connect(DB) as db:
            db.row_factory=sqlite3.Row
            rows=[dict(x) for x in db.execute("SELECT * FROM issues ORDER BY id DESC LIMIT 100")]
        if self.path=="/issues":
            return self.reply(200,json.dumps(rows))
        cards=""
        for r in rows:
            e={k:html.escape(str(v)) for k,v in r.items()}
            cards+=f"""<article><small>#{e['id']} &nbsp; {e['category']} &nbsp; / &nbsp; {e['state']}</small>
            <h2>{e['title']}</h2><p>{e['started']} · {e['deliveries']} webhook deliveries</p>
            <code>{e['fingerprint']} &nbsp; {e['value']}</code></article>"""
        self.reply(200,"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
        <title>Spring Lab | Issues</title><style>body{max-width:820px;margin:46px auto;padding:16px;
        font:16px/1.45 system-ui;color:#172a40;background:#f4f7fa}article{background:white;margin:20px 0;
        padding:24px;border:1px solid #dbe4ea;border-radius:16px}small{color:#00796b;font-weight:bold;
        text-transform:uppercase;letter-spacing:1px}h2{margin:8px 0;font-size:20px}p{color:#53677c}a{color:#016f66}
        </style><small>Spring Lab / local operations</small><h1>Issue history</h1>
        <p>Each alert episode creates one issue. A drift alert calls for investigation. No training job starts automatically.</p>
        <a href="http://127.0.0.1:18515/d/spring-ops/spring-lab">Dashboard</a> · <a href="/issues">JSON</a>
        """+(cards or "<p>No issues recorded.</p>"),"text/html")


if __name__=="__main__":
    with sqlite3.connect(DB) as conn:
        init(conn)
    Thread(target=ThreadingHTTPServer(("",8081),Server).serve_forever,daemon=True).start()
    ThreadingHTTPServer(("",8080),Server).serve_forever()
