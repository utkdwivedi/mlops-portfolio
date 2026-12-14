"""Install the namespaced controller only in our local disposable lab."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import os
import yaml

assert sp.check_output(["kubectl","config","current-context"],text=True).strip()=="k3d-osc-lab"
ns="spring-canary"
cache=Path(os.environ["KUBECONFIG"]).parent/"p4"
cache.mkdir(exist_ok=True)
base="https://github.com/argoproj/argo-rollouts/releases/download/v1.8.3/"
def read(file,src,digest):
    path=cache/file
    if not path.exists():
        sp.run(["curl","-fsSL",base+src,"-o",path],check=True)
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError(file)
    return yaml.safe_load_all(raw)

def apply(items):
    sp.run(["kubectl","apply","--server-side","-f","-"],input=json.dumps(
        dict(kind="List",apiVersion="v1",items=items)),text=True,check=True)

crds=read("argo-full.yaml","install.yaml","6f4f581dab41450ca623a03d246156fa7fa79901f7f01693c5df66f7557fc145")
apply([obj for obj in crds if obj and obj["kind"]=="CustomResourceDefinition"])
sp.run(["kubectl","wait","--for=condition=Established","crd/rollouts.argoproj.io"],check=True)
items=[]
for obj in read("argo-install.yaml","namespace-install.yaml","207d6fa5fceb6804dafaf980e15074a131731bdc6977d85fcbfcf11d9ec993e2"):
    if not obj or obj["kind"]=="ClusterRole":
        continue
    obj["metadata"]["namespace"]=ns
    if obj["kind"]=="Deployment":
        controller=obj["spec"]["template"]["spec"]["containers"][0]
        assert "--namespaced" in controller["args"]
        controller.update(image=json.load(open("monitoring/images.json"))["argo"]["local"],imagePullPolicy="IfNotPresent")
    if obj["kind"]=="RoleBinding":
        obj["subjects"][0]["namespace"]=ns
    items.append(obj)
apply(items)
sp.run(["kubectl","-n",ns,"rollout","status","deployment/argo-rollouts","--timeout=120s"],check=True)
