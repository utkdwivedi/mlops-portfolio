"""Build offline figures from existing predictions. Never fit, tune, or rescore."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from core import ROOT, CFG, metrics, write, digest, check

R = ROOT / "results"


def read(name):
    return json.loads((R / name).read_text())


def uncertainty(test, parts, draws=1000):
    # Sample whole feature profiles with replacement. The fitted model and thresholds stay fixed.
    groups = parts.set_index("id").loc[test.id, "group"].to_numpy()
    keys, inverse = np.unique(groups, return_inverse=True)
    rng = np.random.default_rng(CFG["seed"] + 2)
    y, score = test.label.to_numpy(), test.score.to_numpy()
    cut = read("heldout.json")["selected"]["threshold"]
    flags, half = score >= cut, score >= .5
    table = []
    for _ in range(draws):
        w = np.bincount(rng.integers(0, len(keys), size=len(keys)), minlength=len(keys))[inverse]
        pos = w * y
        r = pos[flags].sum() / pos.sum()
        table.append([roc_auc_score(y, score, sample_weight=w), r, pos[flags].sum()/w[flags].sum(),
                      r - pos[half].sum()/pos.sum()])
    names = ["roc_auc", "recall", "precision", "recall_gain"]
    intervals = dict(zip(names, np.quantile(table, [.025, .975], axis=0).T.tolist()))
    return dict(method="95% percentile bootstrap of held-out profile groups, fixed model and cutoffs",
                seed=CFG["seed"]+2, profiles=len(keys), draws=draws, intervals=intervals)


def build():
    test = read("heldout.json")
    study = read("selection.json")
    parts = pd.read_csv(R / "partitions.csv")
    scored = pd.read_csv(R / "test_scores.csv", float_precision="round_trip")
    check(digest(R / "test_scores.csv") == test["score_sha256"], "Score file changed")
    ci = uncertainty(scored, parts)
    write(R / "uncertainty.json", ci)
    oof = pd.read_csv(R / "development_scores.csv", float_precision="round_trip")
    grid = sorted(set([i/200 for i in range(201)] + [study["threshold"]]))
    curve = [metrics(oof.label.to_numpy(), oof[study["winner"]].to_numpy(), t) for t in grid]
    data = dict(study=study, test=test, ci=ci, curve=curve, floor=CFG["precision_floor"],
                runs=[r["id"] for r in read("mlflow_runs.json")])
    page = (ROOT / "src/report.html").read_text(encoding="utf-8")
    (ROOT / "Credit-study.html").write_text(page.replace("__STUDY__", json.dumps(data)),
                                             encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build()
