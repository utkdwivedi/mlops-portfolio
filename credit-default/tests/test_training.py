import inspect
import json
import joblib
import numpy as np
import pandas as pd
import pytest
from imblearn.over_sampling import RandomOverSampler
from core import (CFG, ROOT, FEATURES, MONEY, STATUS, choose, dataset, digest,
                  ids_digest, metrics, pipeline, ranking)

R = ROOT / "results"
M = ROOT / "model"


def test_threshold_policy():
    y = np.array([0, 0, 1, 1, 0])
    p = np.array([.1, .2, .3, .9, .5])
    assert choose(y, p, .6) == .3
    assert metrics(y, p, .3)["matrix"] == [[2, 1], [0, 2]]
    with pytest.raises(ValueError):
        choose(y, 1-p, 1.0)


def test_pipeline_on_sentinel_data(monkeypatch):
    # Unseen categories and extreme values in validation reveal any preprocessing leak.
    t = pd.DataFrame({k: np.arange(12) for k in MONEY}, index=np.arange(50, 62))
    for name in STATUS:
        t[name] = 0
    y = np.array([0] * 10 + [1] * 2)
    hold = pd.DataFrame({k: [999999] for k in FEATURES}, index=[10001])
    seen = []
    original = RandomOverSampler.fit_resample

    def spy(self, x, labels, **kwargs):
        seen.append(list(x.index))
        return original(self, x, labels, **kwargs)
    monkeypatch.setattr(RandomOverSampler, "fit_resample", spy)
    model = pipeline("logistic_ros").fit(t, y)
    assert model.predict_proba(hold).shape == (1, 2)
    assert seen == [list(t.index)]
    assert (model.named_steps["prep"].named_transformers_["money"].mean_ == 5.5).all()
    assert len(model.named_steps["sample"].sample_indices_) == 16


def test_freeze_and_reload():
    frozen = json.loads((M / "freeze.json").read_text())
    for path, expected in frozen["sha256"].items():
        assert digest(ROOT / path) == expected
    assert frozen["max_reload_diff"] == 0
    assert frozen["audit"]["forbidden_ids"] == 0
    assert frozen["reload_rows"] == frozen["audit"]["fit_rows"]
    bundle = joblib.load(M / "credit.joblib")
    assert bundle["cutoff"] == frozen["cutoff"]
    assert not set(CFG["excluded"]).intersection(bundle["schema"]["features"])
    assert list(bundle["pipeline"].feature_names_in_) == FEATURES


def test_actual_folds():
    x, y, groups = dataset()
    parts = pd.read_csv(R / "partitions.csv").set_index("id")
    assert parts.index.is_unique and parts.index.equals(x.index)
    assert np.array_equal(groups, parts.group)
    assert parts.groupby("group").validation_fold.nunique().max() == 1
    assert set(parts.validation_fold) == set(range(6))
    dev = parts[parts.validation_fold > 0]
    holdout = parts.index[parts.validation_fold == 0]
    assert ids_digest(holdout) == json.loads((M / "freeze.json").read_text())["test_id_hash"]
    audit = pd.read_csv(R / "folds.csv")
    assert len(audit) == 20
    for row in audit.itertuples():
        tr = dev.index[dev.validation_fold != row.fold]
        va = dev.index[dev.validation_fold == row.fold]
        assert set(tr).isdisjoint(holdout) and set(va).isdisjoint(holdout)
        assert (ids_digest(tr), ids_digest(va)) == (row.fit_id_hash, row.validation_id_hash)
        assert row.fit_rows == len(tr) == row.scaler_rows
        assert row.validation_rows == len(va)
        assert row.profile_overlap == row.forbidden_ids == 0
        sampled = tr
        if row.candidate.endswith("_ros"):
            sampler = RandomOverSampler(sampling_strategy=CFG["oversampling_ratio"], random_state=CFG["seed"])
            sampler.fit_resample(x.loc[tr], y.loc[tr])
            sampled = tr[sampler.sample_indices_]
            assert len(sampled) > len(tr)
        assert len(sampled) == row.sampled_rows
        assert ids_digest(sampled) == row.sampled_id_hash
        assert not set(sampled).intersection(va.union(holdout))


def test_selection_only_uses_development_rows():
    selection = json.loads((R / "selection.json").read_text())
    scores = pd.read_csv(R / "development_scores.csv", float_precision="round_trip")
    parts = pd.read_csv(R / "partitions.csv")
    assert scores.id.is_unique
    assert set(scores.id) == set(parts.loc[parts.validation_fold > 0, "id"])
    summary = []
    for name in CFG["candidates"]:
        perf = [ranking(v.label, v[name]) for _, v in scores.groupby("fold")]
        summary.append((-np.mean([p["average_precision"] for p in perf]),
                        -np.mean([p["roc_auc"] for p in perf]), name))
    winner = min(summary)[2]
    assert selection["winner"] == winner
    assert choose(scores.label, scores[winner], CFG["precision_floor"]) == selection["threshold"]
    assert selection["selected"]["precision"] >= CFG["precision_floor"]
