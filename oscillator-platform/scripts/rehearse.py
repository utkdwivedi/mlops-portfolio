"""Record real loopback availability through the test release and its Git revert."""
import json
import pathlib
import subprocess
import threading
import time
import urllib.request

base = pathlib.Path(__file__).resolve().parents[1]
stop = threading.Event()
samples = []


def watch():
    while not stop.is_set():
        try:
            with urllib.request.urlopen("http://127.0.0.1:18514/ready",timeout=2) as r:
                result = json.load(r)["release"]
        except Exception as error:
            result = "error:" + type(error).__name__
        samples.append((time.time(),result))
        stop.wait(.35)


thread = threading.Thread(target=watch)
thread.start()
try:
    for stage in ("upgrade","rollback"):
        subprocess.run(["bash","scripts/lab-check.sh",stage],cwd=base,check=True)
finally:
    stop.set()
    thread.join()
    print(json.dumps({"samples":len(samples),"counts":{v:sum(x==v for _,x in samples)
           for v in sorted(set(x for _,x in samples))},"seconds":round(samples[-1][0]-samples[0][0],2)}))
