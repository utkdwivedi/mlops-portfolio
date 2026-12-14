"""Run with no competing predictions so both pods see well-defined input windows."""
import json
import time
import subprocess as sp
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError

def fetch(port,path,body=None):
    req=Request(f"http://127.0.0.1:{port}{path}",data=None if body is None else json.dumps(body).encode(),
                headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=15) as resp:
        return json.load(resp)

def wait(fn,seconds=75):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if v:=fn():
            return v
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {fn}")

def metric(expr):
    return fetch(18516,"/api/v1/query?"+urlencode({"query":expr}))["data"]["result"]

def read_windows():
    return {i["metric"]["pod"]:float(i["value"][1]) for i in metric(
        'oscillator_window_completed_seconds{namespace="oscillator"}')}

def exercise(shift):
    before=read_windows()
    assert len(before)==2
    for _ in range(24):
        points=[dict(time_s=i%6,damping_ratio=.44 if shift else .075+.05*(i%8),omega_rad_s=1.2) for i in range(256)]
        assert len(fetch(18514,"/predict/batch",{"points":points})["predictions"])==256
    def updated():
        stamps=read_windows()
        if stamps.keys()!=before.keys() or not all(stamps[k]>v for k,v in before.items()):
            return
        values={i["metric"]["pod"]:float(i["value"][1]) for i in metric('oscillator_damping_psi{namespace="oscillator"}')}
        recording=metric("spring:fresh_psi")
        if recording and len(values)==2 and all((v>.25)==shift for v in values.values()):
            psi=float(recording[0]["value"][1])
            if abs(max(values.values())-psi)<1e-8:
                return dict(window_completed=stamps,psi=values,recorded_max=psi)
    return wait(updated)

def log_probe():
    try:
        fetch(18514,"/predict",dict(time_s=99,damping_ratio=.2,omega_rad_s=1.2))
        raise ValueError("Out-of-range request accepted")
    except HTTPError as e:
        assert e.code==422
        rid=e.headers["X-Request-ID"]
        assert rid and len(rid)==32
    query='{app="oscillator",scope="stable"} |= "'+rid+'"'
    def match():
        data=fetch(18515,"/api/datasources/proxy/uid/spring-loki/loki/api/v1/query_range?"+
                   urlencode(dict(query=query,limit=2,since="2m")))["data"]["result"]
        if data:
            event=json.loads(data[0]["values"][0][1])
            assert event["request_id"]==rid and event["code"]==422
            return dict(logql=query,request_id=rid,event=event)
    return wait(match)

def reviews():
    return [r for r in fetch(18517,"/issues") if r["category"]=="retraining review"]

def replay(issue):
    # Simulate a transport retry over the cluster-internal receiver port.
    proc=sp.Popen(["kubectl","-n","spring-monitor","port-forward","--address=127.0.0.1",
                   "svc/receiver","18481:8081"],stdout=sp.PIPE,text=True)
    try:
        assert "Forwarding from" in proc.stdout.readline()
        alert=dict(fingerprint=issue["fingerprint"],startsAt=issue["started"],status="firing",
                   labels=dict(alertname="DampingDistributionShift"),annotations=dict(summary=issue["title"],value=issue["value"]))
        assert fetch(18481,"/alerts",dict(alerts=[alert]))["accepted"]
    finally:
        proc.terminate()
        proc.wait(timeout=6)

def run():
    if sp.check_output(["kubectl","config","current-context"],text=True).strip()!="k3d-osc-lab":
        raise ValueError("Unexpected context")
    result=dict(started=datetime.now(timezone.utc).isoformat(),synthetic=True,points_per_stage=6144)
    result["request_trace"]=log_probe()
    result["balanced"]=exercise(False)
    wait(lambda: all(r["state"]=="resolved" for r in reviews()))
    existing={r["id"] for r in reviews()}
    def new():
        return [r for r in reviews() if r["id"] not in existing]
    print("Balanced input and trace verified",flush=True)
    try:
        result["shifted"]=exercise(True)
        issue=wait(lambda: next((r for r in new() if r["state"]=="firing"),None))
        result["firing"]=issue
        replay(issue)
        assert len(new())==1 and new()[0]["deliveries"]==issue["deliveries"]+1
        result["retry"]=new()[0]
        print("Shift alert and deduplication verified",flush=True)
    finally:
        result["restored"]=exercise(False)
    result["resolved"]=wait(lambda: next((r for r in new() if r["state"]=="resolved"),None))
    assert len(new())==1 and result["resolved"]["id"]==issue["id"]
    result["finished"]=datetime.now(timezone.utc).isoformat()
    path=Path("evidence/phase4/drift.json")
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(result,indent=2)+"\n")
    print("Recovery verified",path)

if __name__=="__main__":
    run()
