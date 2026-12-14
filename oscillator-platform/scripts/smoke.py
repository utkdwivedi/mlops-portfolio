import json
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
from math import isclose

url=sys.argv[1].rstrip("/")
meta=json.loads((Path(__file__).resolve().parents[1]/"model/manifest.json").read_text())
def get(route, payload=None):
    req=urllib.request.Request(url+route,data=json.dumps(payload).encode() if payload is not None else None,
                               headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=4) as r:
        return json.load(r)

for n in range(60):
    try:
        health=get("/health")
        ready=get("/ready")
        break
    except OSError:
        if n==59: raise
        time.sleep(1)
assert ready["sha256"]==meta["sha256"] and ready["model_version"]==meta["version"]
if len(sys.argv)>2: assert ready["release"]==sys.argv[2], ready
point=dict(time_s=1.25,damping_ratio=.2,omega_rad_s=1.4)
response=get("/predict",point)
assert response["model_version"]==meta["version"]
got=response["predictions"][0]
expected=json.loads((Path(__file__).resolve().parents[1]/"model/golden.json").read_text())
for name,value in expected.items():
    assert isclose(got[name],value,abs_tol=1e-5), (name,value,got)
try:
    get("/predict",dict(point,time_s=99))
    raise AssertionError("out-of-range accepted")
except urllib.error.HTTPError as e:
    assert e.code==422
print(json.dumps(dict(health=health,ready=ready,request=point,response=response,out_of_domain=422),indent=2))
