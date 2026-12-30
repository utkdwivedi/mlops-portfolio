"""Bounded per-replica feature windows and best-effort log delivery."""
from bisect import bisect_left
import json
import math
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Event, Lock, Thread
import time
from urllib.request import Request, urlopen
from prometheus_client import Gauge, Counter

REF=json.loads((Path(__file__).resolve().parents[1]/"model/reference.json").read_text())


def psi(counts):
    if len(counts)!=len(REF["counts"]) or sum(counts)!=REF["window"] or min(counts)<0:
        raise ValueError("Expected a full non-negative histogram")
    a=REF["smoothing"]
    ptotal=sum(counts)+a*len(counts)
    qtotal=sum(REF["counts"])+a*len(counts)
    value=0.
    for x,y in zip(counts,REF["counts"]):
        p,q=(x+a)/ptotal,(y+a)/qtotal
        value+=(p-q)*math.log(p/q)
    return value


class Drift:
    def __init__(self, registry):
        self.lock=Lock()
        self.bins=[0]*len(REF["counts"])
        self.n=0
        self.value=Gauge("oscillator_damping_psi","PSI of last complete local window",registry=registry)
        self.stamp=Gauge("oscillator_window_completed_seconds","Unix timestamp of the last complete local window",registry=registry)
        self.windows=Counter("oscillator_windows","Completed non-overlapping windows",registry=registry)
        self.shifted=Counter("oscillator_shifted_windows","Windows beyond the PSI threshold",registry=registry)

    def add(self, points):
        with self.lock:
            for p in points:
                self.bins[bisect_left(REF["upper_cuts"],p.damping_ratio)]+=1
                self.n+=1
                if self.n==REF["window"]:
                    v=psi(self.bins)
                    self.value.set(v)
                    self.stamp.set(time.time())
                    self.windows.inc()
                    if v>REF["threshold"]:
                        self.shifted.inc()
                    self.bins=[0]*len(self.bins)
                    self.n=0


class LogForwarder:
    def __init__(self, registry):
        self.q=Queue(maxsize=8192)
        self.stop=Event()
        self.thread=None
        self.dropped=Counter("oscillator_dropped_logs","Unsent prediction logs",registry=registry)
        self.sent=Counter("oscillator_sent_logs","Loki accepted prediction logs",registry=registry)

    def start(self, url, pod, release, scope):
        if not url:
            return
        self.url=url
        self.labels={"app":"oscillator","pod":pod,"release":release,"scope":scope}
        self.stop.clear()
        self.thread=Thread(target=self.worker,daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(4)
            self.thread=None

    def emit(self, record):
        if self.thread:
            try:
                self.q.put_nowait([str(time.time_ns()),record])
            except Full:
                self.dropped.inc()

    def worker(self):
        while not self.stop.is_set() or not self.q.empty():
            values=[]
            end=time.monotonic()+.5
            while len(values)<512:
                try:
                    values.append(self.q.get(timeout=max(0,end-time.monotonic())))
                except Empty:
                    break
            if not values:
                continue
            values.sort(key=lambda item:int(item[0]))
            body=json.dumps({"streams":[{"stream":self.labels,"values":values}]}).encode()
            req=Request(self.url,body,{"Content-Type":"application/json"})
            for attempt in range(3):
                try:
                    with urlopen(req,timeout=1.5) as r:
                        if r.status!=204:
                            raise OSError("Loki rejected logs")
                    self.sent.inc(len(values))
                    break
                except Exception:
                    if attempt==2:
                        self.dropped.inc(len(values))
                    else:
                        self.stop.wait(.3*(attempt+1))
