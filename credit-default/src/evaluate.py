"""A single held-out scoring pass. Retrying tracking uses the saved scores."""
import json
import joblib
import numpy as np
import pandas as pd
from core import ROOT, CFG, check, dataset, digest, ids_digest, metrics, ranking, split, write
from tracker import export, log, run


def evaluate():
    out, model = ROOT / "results", ROOT / "model"
    check(not (out / "heldout.json").exists(), "Evaluation already complete. Read results/heldout.json.")
    freeze = json.loads((model / "freeze.json").read_text())
    for name, fingerprint in freeze["sha256"].items():
        check(digest(ROOT / name) == fingerprint, "Frozen file changed: " + name)
    bundle = joblib.load(model / "credit.joblib")
    check(bundle["cutoff"] == freeze["cutoff"] and bundle["winner"] == freeze["winner"],
          "Bundle and freeze disagree")
    scores_path = out / "test_scores.csv"
    if not scores_path.exists():
        x, y, g = dataset()
        dev, test = split(x, y, g)
        check(ids_digest(x.index[test]) == freeze["test_id_hash"], "Wrong holdout")
        check(not set(g[dev]).intersection(g[test]), "Profile overlap")
        check(list(x) == bundle["schema"]["features"], "Feature schema mismatch")
        scores = bundle["pipeline"].predict_proba(x.iloc[test])[:, 1].astype(float)
        check(len(scores) == len(test) and np.isfinite(scores).all(), "Bad prediction vector")
        temp = scores_path.with_suffix(".tmp")
        pd.DataFrame(dict(id=x.index[test], label=y.iloc[test].to_numpy(), score=scores)).to_csv(
            temp, index=False, lineterminator="\n")
        temp.replace(scores_path)
    data = pd.read_csv(scores_path, float_precision="round_trip")
    check(ids_digest(data.id) == freeze["test_id_hash"], "Unexpected saved test IDs")
    y, s = data.label.to_numpy(), data.score.to_numpy()
    baseline = metrics(y, s, .5)
    selected = metrics(y, s, freeze["cutoff"])
    results = dict(model=freeze["winner"], version=CFG["version"], n=len(y), positives=int(y.sum()),
                   prevalence=float(y.mean()), **ranking(y, s), baseline=baseline, selected=selected,
                   recall_change=selected["recall"]-baseline["recall"],
                   extra_true_positives=selected["tp"]-baseline["tp"],
                   extra_false_positives=selected["fp"]-baseline["fp"],
                   score_sha256=digest(scores_path), floor_met_on_test=selected["precision"] >= CFG["precision_floor"])
    params = dict(winner=freeze["winner"], cutoff=freeze["cutoff"], precision_floor=CFG["precision_floor"],
                  selection_metric="mean fold AP", model_hash=freeze["sha256"]["model/credit.joblib"])
    with run("Frozen holdout", params) as rid:
        results["run_id"] = rid
        temp = out / "heldout.json"
        scratch = ROOT / ".tracking/heldout.json"
        write(scratch, results)
        values = {k: results[k] for k in ["roc_auc", "average_precision", "recall_change", "prevalence"]}
        for name in ["baseline", "selected"]:
            values.update({name+"_"+k: v for k, v in results[name].items() if k != "matrix"})
        log(values, [scratch, model / "credit.joblib", model / "schema.json", model / "freeze.json",
                     out / "folds.csv", out / "selection.json", ROOT / "requirements.lock", scores_path])
    ids = [r["id"] for r in json.loads((out / "training_runs.json").read_text())]
    export(ids + [rid], out / "mlflow_runs.json")
    write(temp, results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    evaluate()
