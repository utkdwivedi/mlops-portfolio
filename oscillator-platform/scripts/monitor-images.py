"""Populate only the Docker registry on this machine, checking dependency digests."""
import json
import subprocess as sp
from urllib.request import urlopen,Request

for name,entry in json.load(open("monitoring/images.json")).items():
    src=entry.get("upstream")
    if not src:
        continue
    if sp.run(["docker","image","inspect",src],stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode:
        sp.run(["docker","pull",src],check=True)
    if "local" not in entry:
        continue
    target,digest=entry["local"].split("@")
    if target!="localhost:15050/spring-"+name:
        raise ValueError(target)
    tag=target+":v4"
    sp.run(["docker","tag",src,tag],check=True)
    sp.run(["docker","push","-q",tag],check=True)
    req=Request("http://127.0.0.1:15050/v2/spring-"+name+"/manifests/"+digest,
                headers={"Accept":"application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"})
    with urlopen(req,timeout=10) as r:
        if r.headers.get("Docker-Content-Digest")!=digest:
            raise ValueError(tag)
