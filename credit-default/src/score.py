"""Score a synthetic example with the locally trained bundle."""
import json
import math
import sys
from pathlib import Path
import joblib
import pandas as pd
from core import ROOT, check, digest


def load():
    path = ROOT / "model/credit.joblib"
    frozen = json.loads((ROOT / "model/freeze.json").read_text())
    check(digest(path) == frozen["sha256"]["model/credit.joblib"], "Model checksum mismatch")
    return joblib.load(path)


def score(bundle, record):
    schema = bundle["schema"]
    check(type(record) is dict and set(record) == set(schema["features"]), "Expected the 19 financial fields only")
    for name, value in record.items():
        check(type(value) in (int, float) and math.isfinite(value), f"Invalid number for {name}")
        if name in schema["status_levels"]:
            check(value in schema["status_levels"][name], f"Unseen code for {name}")
        if name.startswith("PAY_AMT"):
            check(value >= 0, f"Negative payment for {name}")
    check(record["LIMIT_BAL"] > 0, "Expected a positive credit limit")
    frame = pd.DataFrame([record], columns=schema["features"])
    value = float(bundle["pipeline"].predict_proba(frame)[0, 1])
    return dict(version=bundle["version"], model=bundle["winner"], score=value,
                threshold=bundle["cutoff"], above_threshold=value >= bundle["cutoff"],
                scope="Historical research example only")


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "example.json"
    print(json.dumps(score(load(), json.loads(source.read_text(encoding="utf-8-sig"))), indent=2))
