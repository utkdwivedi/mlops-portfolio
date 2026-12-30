"""Exercise an isolated Argo rollout and record the controller's decisions."""
import json
import subprocess as sp
import threading
import time
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import yaml
import uuid

ns="spring-canary"
name="spring-probe"
out=Path("evidence/phase4")
out.mkdir(exist_ok=True,parents=True)
def cli(*args,body=None):
    return sp.check_output(["kubectl","-n",ns,*args],text=True,input=body)
def get(kind,*args):
    return json.loads(cli("get",kind,*args,"-o","json"))
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
def until(fn,timeout=145):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if result:=fn():
            return result
        time.sleep(1)
    raise RuntimeError(get("rollout",name)["status"])

if cli("config","current-context").strip()!="k3d-osc-lab":
    raise ValueError("Wrong Kubernetes context")
node=sp.check_output(["docker","inspect","-f","{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}","k3d-osc-lab-server-0"],text=True).strip()
def predict():
    req=Request(f"http://{node}:31819/predict",b'{"time_s":1,"omega_rad_s":1,"damping_ratio":0.2}',{"Content-Type":"application/json"})
    try:
        r=urlopen(req,timeout=2)
    except HTTPError as ex:
        r=ex
    except OSError:
        return "transport error"
    with r:
        if r.status==200:
            assert json.load(r)["model_version"]=="spring-1.0.0"
        return f"{r.headers.get('X-Release')}/{r.status}"

stop=threading.Event()
traffic=[]
def drive():
    while not stop.is_set():
        traffic.append(predict())
        stop.wait(.05)

report={"started":now(),"namespace":ns,"service":"spring-probe","replicas":5,"target_percent":20}
objects=list(yaml.safe_load_all(Path(__file__).with_name("probe.yaml").read_text()))
nonce=uuid.uuid4().hex[:10]
objects[-1]["spec"]["template"]["metadata"]["annotations"]["trial"]=nonce
# Delete only the previous exercise, never the serving Deployment.
cli("delete","rollout",name,"--ignore-not-found","--cascade=foreground","--timeout=90s")
for obj in objects:
    cli("apply","-f","-",body=json.dumps(obj))
def ready():
    s=get("rollout",name)["status"]
    return s.get("phase")=="Healthy" and s.get("readyReplicas")==5 and s["stableRS"]
baseline=until(ready)
report["baseline"]=baseline
assert predict()=="base/200"
worker=threading.Thread(target=drive,daemon=True)
worker.start()

def exercise(tag,old):
    trial={"started":now(),"states":[]}
    patch=[{"op":"replace","path":"/spec/template/spec/containers/0/image","value":"localhost:15050/spring-probe:"+tag}]
    cli("patch","rollout",name,"--type=json","-p",json.dumps(patch))
    sample=[]
    def observe():
        s=get("rollout",name)["status"]
        new=s.get("currentPodHash")
        state=[s.get("phase"),s.get("currentStepIndex"),new,s.get("stableRS"),s.get("abort",False)]
        if not trial["states"] or trial["states"][-1][1:]!=state:
            trial["states"].append([now(),*state])
            print(trial["states"][-1],flush=True)
        if new and new!=old:
            if state[1] in (1,2) and not state[4]:
                sample.append(len(traffic))
            if tag=="healthy" and s.get("stableRS")==new and s.get("phase")=="Healthy" and s.get("readyReplicas")==5:
                return new
            if tag=="fault" and s.get("abort") and s.get("stableRS")==old and s.get("phase")=="Degraded":
                return new
    candidate=until(observe)
    assert len(sample)>1
    counts=Counter(traffic[sample[0]:sample[-1]])
    key="fault/503" if tag=="fault" else "healthy/200"
    assert 0<counts[key]<sum(counts.values()) and not counts["transport error"],counts
    trial["during_canary"]=counts
    trial["candidate"]=candidate
    runs=[x for x in get("analysisruns")["items"] if candidate in x["metadata"]["name"]]
    run=runs[-1]
    trial["analysis"]={"name":run["metadata"]["name"],"phase":run["status"]["phase"],
                       "metrics":run["status"]["metricResults"]}
    assert run["status"]["phase"]==("Successful" if tag=="healthy" else "Failed")
    if tag=="fault":
        query='sum(max_over_time(oscillator_requests_total{namespace="spring-canary",revision="'+candidate+'",code="503"}[1m]))'
        url="http://127.0.0.1:18516/api/v1/query?"+urlencode({"query":query})
        trial["observed_503s"]=float(json.load(urlopen(url,timeout=5))["data"]["result"][0]["value"][1])
        assert trial["observed_503s"]>=8
    winner=old if tag=="fault" else candidate
    def settled():
        replicas={rs["metadata"]["labels"]["rollouts-pod-template-hash"]:rs["status"].get("readyReplicas",0)
                  for rs in get("replicasets","-l","app=spring-probe")["items"]}
        return replicas.get(winner)==5 and sum(replicas.values())==5 and replicas
    trial["ready_replicas"]=until(settled)
    time.sleep(2)
    trial["after"]=Counter(predict() for _ in range(100))
    assert trial["after"]=={"healthy/200":100},trial
    trial["finished"]=now()
    report[tag]=trial
    return winner

try:
    promoted=exercise("healthy",baseline)
    exercise("fault",promoted)
    uid=get("rollout",name)["metadata"]["uid"]
    report["all_background_requests"]=Counter(traffic)
    report["events"]=[dict(at=e.get("lastTimestamp"),reason=e["reason"],message=e["message"])
                      for e in get("events","--field-selector","involvedObject.name=spring-probe")["items"]
                      if e["involvedObject"]["uid"]==uid]
    report["finished"]=now()
    (out/"canary.json").write_text(json.dumps(report,indent=2)+"\n")
finally:
    stop.set()
    worker.join(5)
# Evidence is complete. Remove only the throwaway exercise after verifying automatic recovery.
cli("delete","rollout",name,"--cascade=foreground")
cli("delete","service",name)
print("Healthy promoted, fault aborted and 100 consecutive responses verified.")
