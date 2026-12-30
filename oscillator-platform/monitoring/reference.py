"""Reproduce the fixed training histogram from the Phase 2 case manifest."""
import csv
import hashlib
import json
import sys
from bisect import bisect_left
from pathlib import Path

path=Path(sys.argv[1])
digest=hashlib.sha256(path.read_bytes()).hexdigest()
if digest!="dace09a9b14337467176734ab0b18b768d205a98b8cd5136db561ba222daf08d":
    raise SystemExit("Unexpected Phase 2 dataset")
cuts=[.10,.15,.20,.25,.30,.35,.40]
counts=[0]*8
with path.open(encoding="utf-8") as f:
    for row in csv.DictReader(f):
        if row["split"]=="train":
            counts[bisect_left(cuts,float(row["damping_ratio"]))]+=1
assert sum(counts)==20000
print(json.dumps(dict(feature="damping_ratio", upper_cuts=cuts, counts=counts,
                      source_sha256=digest,window=256,threshold=.25,smoothing=.5),indent=2))
