"""Verify k6 samples against its summary and archive only non-sensitive test data."""
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

root=Path(os.getenv("OSC_HOME","/var/tmp/osc-phase3-9302"))/"p4"/"runs"
dest=Path("evidence/phase4")
dest.mkdir(exist_ok=True,parents=True)
archive=Path("../Oscillator-load-evidence.zip")

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def stats(folder):
    load=json.loads((folder/"summary.json").read_text())
    metrics=load["metrics"]
    spec=json.loads((folder/"deployment.json").read_text())["spec"]
    api=spec["template"]["spec"]["containers"][0]
    durations=[]
    errors=invalid=0
    samples=folder/"raw.csv.gz"
    with gzip.open(samples,"rt") as f:
        for stamp,iteration,status,duration,valid in csv.reader(f):
            durations.append(float(duration))
            errors+=int(status!="200")
            invalid+=int(valid!="1")
    durations.sort()
    n=len(durations)
    assert n==metrics["http_reqs"]["values"]["count"]
    assert errors==metrics["http_req_failed"]["values"]["passes"]
    assert invalid==metrics["checks"]["values"]["fails"]
    p={}
    for q,key in [(50,"med"),(95,"p(95)"),(99,"p(99)")]:
        index=(n-1)*q/100
        a,b=math.floor(index),math.ceil(index)
        time=durations[a]+(durations[b]-durations[a])*(index-a)
        assert math.isclose(time,metrics["http_req_duration"]["values"][key],abs_tol=1e-6)
        p[f"p{q}_ms"]=round(time,4)
    ok=all(test["ok"] for m in metrics.values() for test in m.get("thresholds",{}).values())
    assert ok==(int((folder/"exit").read_text())==0)
    return dict(name=folder.name,started=(folder/"start").read_text().strip(),ended=(folder/"end").read_text().strip(),
                image=api["image"],replicas=spec["replicas"],resources=api["resources"],
                requested_rps=load["rate"],seconds=load["seconds"],requests=n,
                achieved_rps=round(metrics["http_reqs"]["values"]["rate"],4),
                dropped=metrics["dropped_iterations"]["values"]["count"],http_errors=errors,
                failed_checks=invalid,**p,passed=ok,sample_sha256=digest(samples))

folders=sorted((d for d in root.iterdir() if (d/"raw.csv.gz").exists()),key=lambda d:(d/"start").read_text())
assert folders
data=[stats(d) for d in folders]
description="""Local k6 testing for Spring Lab
Each raw.csv.gz row contains client completion time (Unix ms), iteration, HTTP status, request duration (ms), and response check pass (1 or 0). No header.
Dropped iterations never reach the service. Their counts are in summary.json.
The load generator shares the same WSL host as K3s. See monitoring/load.js for deterministic inputs.
"""
with ZipFile(archive,"w",compression=ZIP_DEFLATED) as z:
    z.writestr("README.txt",description)
    z.writestr("runs.json",json.dumps(data,indent=2))
    z.write("monitoring/load.js","load.js")
    for d in folders:
        for f in ("raw.csv.gz","summary.json","start","end","exit","k6.log"):
            z.write(d/f,d.name+"/"+f)
with ZipFile(archive) as z:
    assert z.testzip() is None
report=dict(host=next(x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),
            cpu_threads=os.cpu_count(),memory_kib=int(Path("/proc/meminfo").read_text().split()[1]),
            k6=json.load(open("monitoring/images.json"))["k6"]["upstream"],runs=data,archive_sha256=digest(archive))
(dest/"load.json").write_text(json.dumps(report,indent=2)+"\n")
for run in data:
    print(run["name"],run["requests"],run["achieved_rps"],run["p50_ms"],run["p95_ms"],run["p99_ms"],
          run["http_errors"],run["failed_checks"],run["dropped"],run["passed"])
