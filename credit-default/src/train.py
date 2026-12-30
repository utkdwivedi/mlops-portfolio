"""Fit only development rows. Select the model and threshold before scoring the holdout."""
import os
os.environ.update(OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from core import (CFG, FEATURES, ROOT, STATUS, MONEY, check, choose, dataset, digest,
                  folds, ids_digest, metrics, pipeline, ranking, split, write)
from tracker import export, log, run


def audit(pipe, x, y, held_ids, group_overlap):
    fit = pipe.named_steps
    scale = fit["prep"].named_transformers_["money"]
    enc = fit["prep"].named_transformers_["status"]
    check(scale.n_samples_seen_ == len(x) and np.allclose(scale.mean_, x[MONEY].mean()),
          "Scaler did not fit exclusively on the source training rows")
    for name, values in zip(STATUS, enc.categories_):
        check(set(values) == set(x[name]), "Unexpected category in training")
    sampler = fit["sample"]
    indices = np.arange(len(x)) if sampler == "passthrough" else sampler.sample_indices_
    check(indices.min() == 0 and indices.max() < len(x), "Sampler out of range")
    selected = x.index.to_numpy()[indices]
    check(set(selected) == set(x.index), "Sampler lost or added a client")
    bad = len(set(selected).intersection(held_ids))
    check(not bad and not group_overlap, "Excluded IDs or profiles in training")
    return dict(fit_rows=len(x), fit_id_hash=ids_digest(x.index), sampled_rows=len(indices),
                positives_before=int(y.sum()), positives_after=int(y.iloc[indices].sum()),
                scaler_rows=int(scale.n_samples_seen_), sampled_id_hash=ids_digest(selected),
                forbidden_ids=bad, profile_overlap=group_overlap)


def main():
    out, model = ROOT / "results", ROOT / "model"
    for path in (out, model):
        path.mkdir(exist_ok=True)
    check(not (model / "freeze.json").exists() and not (out / "heldout.json").exists(),
          "Use a fresh output directory for a new training experiment")
    x, y, groups = dataset()
    dev, test = split(x, y, groups)
    test_ids = set(x.index[test])
    xd, yd, gd = x.iloc[dev], y.iloc[dev], groups[dev]
    cv = list(folds(yd, gd, CFG["cv_seed"]))
    fold_number = np.zeros(len(x), dtype=int)
    for i, (tr, va) in enumerate(cv, 1):
        fold_number[dev[va]] = i
    check(np.count_nonzero(fold_number) == len(dev), "Incomplete development split")
    pd.DataFrame(dict(id=x.index, group=groups, validation_fold=fold_number)).to_csv(
        out / "partitions.csv", index=False, lineterminator="\n")
    schema = dict(features=FEATURES, historical_amounts=MONEY, categorical=STATUS,
                  status_levels={k: sorted(map(int, xd[k].unique())) for k in STATUS},
                  excluded=CFG["excluded"], positive_class=1, version=CFG["version"])
    write(model / "schema.json", schema)
    comparison, all_scores, runs = [], {}, []
    fold_rows = []
    for name in CFG["candidates"]:
        family = name.split("_")[0]
        params = dict(estimator=family, sampling="random" if name.endswith("_ros") else "none",
                      folds=len(cv), **CFG[family])
        if name.endswith("_ros"):
            params["sampling_ratio"] = CFG["oversampling_ratio"]
        with run(name, params) as rid:
            runs.append(rid)
            oof = np.full(len(dev), np.nan)
            rows = []
            for i, (tr, va) in enumerate(cv, 1):
                check(np.isnan(oof[va]).all(), "Repeated validation prediction")
                xt, yt = xd.iloc[tr], yd.iloc[tr]
                val = xd.iloc[va]
                clf = pipeline(name).fit(xt, yt)
                details = audit(clf, xt, yt, test_ids | set(val.index),
                                len(set(gd[tr]).intersection(gd[va])))
                preds = clf.predict_proba(val)[:, 1]
                check(len(preds) == len(va), "Validation rows were resampled")
                oof[va] = preds
                score = ranking(yd.iloc[va], preds)
                log({"validation_" + k: v for k, v in score.items()}, step=i)
                rows.append(dict(candidate=name, fold=i, validation_rows=len(va),
                                 validation_id_hash=ids_digest(val.index), **details, **score))
            check(np.isfinite(oof).all(), "Missing OOF prediction")
            fold_rows.extend(rows)
            all_scores[name] = oof
            scores = {f"mean_{k}": float(np.mean([r[k] for r in rows]))
                      for k in ["roc_auc", "average_precision"]}
            scores.update({"oof_" + k: v for k, v in ranking(yd, oof).items()})
            scores["oof_recall_at_half"] = metrics(yd, oof, .5)["recall"]
            comparison.append(dict(candidate=name, run_id=rid, **scores))
            report = out / (name + ".json")
            write(report, dict(scores=scores, folds=rows))
            log(scores, [report])
            print(name, scores, flush=True)

    comparison.sort(key=lambda r: (-r["mean_average_precision"], -r["mean_roc_auc"], r["candidate"]))
    winner = comparison[0]["candidate"]
    oof = all_scores[winner]
    threshold = choose(yd, oof, CFG["precision_floor"])
    pd.DataFrame(fold_rows).to_csv(out / "folds.csv", index=False, lineterminator="\n")
    pd.DataFrame(dict(id=xd.index, fold=fold_number[dev], label=yd.to_numpy(), **all_scores)).to_csv(
        out / "development_scores.csv", index=False, lineterminator="\n")
    summary = dict(rows=len(x), profiles=len(set(groups)), development=len(dev), test=len(test),
                   development_defaults=int(yd.sum()), test_id_hash=ids_digest(test_ids),
                   winner=winner, threshold=threshold, models=comparison,
                   baseline=metrics(yd, oof, .5), selected=metrics(yd, oof, threshold))
    write(out / "selection.json", summary)
    final = pipeline(winner).fit(xd, yd)
    final_audit = audit(final, xd, yd, test_ids, len(set(gd).intersection(groups[test])))
    bundle = dict(pipeline=final, cutoff=threshold, schema=schema, version=CFG["version"], winner=winner)
    artifact = model / "credit.joblib"
    joblib.dump(bundle, artifact, compress=3)
    restored = joblib.load(artifact)
    a, b = final.predict_proba(xd), restored["pipeline"].predict_proba(xd)
    check(np.array_equal(a, b), "Reload changed predictions")
    paths = [ROOT / "protocol.json", ROOT / "requirements.lock", ROOT / "src/core.py",
             ROOT / "src/train.py", ROOT / "src/evaluate.py", out / "partitions.csv",
             out / "selection.json", out / "development_scores.csv", model / "schema.json", artifact]
    freeze = dict(winner=winner, cutoff=threshold, test_id_hash=summary["test_id_hash"],
                  sha256={f.relative_to(ROOT).as_posix(): digest(f) for f in paths},
                  audit=final_audit, reload_rows=len(dev), max_reload_diff=float(np.max(abs(a - b))))
    write(model / "freeze.json", freeze)
    export(runs, out / "training_runs.json")
    print("FROZEN", winner, threshold, flush=True)


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
