import json
import numpy as np
import pandas as pd
import pytest
from core import ROOT, digest, metrics, ranking
from score import load, score

R = ROOT / "results"


def test_score_and_contract():
    model = load()
    example = json.loads((ROOT / "example.json").read_text())
    a, b = score(model, example), score(load(), example)
    assert a == b and 0 <= a["score"] <= 1
    assert a["above_threshold"] == (a["score"] >= model["cutoff"])
    for invalid in [dict(example, ID=8), dict(example, SEX=2), dict(example, PAY_0=99),
                    dict(example, PAY_AMT1=float("nan")), dict(example, LIMIT_BAL=False), {}]:
        with pytest.raises(ValueError):
            score(model, invalid)


def test_one_heldout_vector():
    result = json.loads((R / "heldout.json").read_text())
    assert digest(R / "test_scores.csv") == result["score_sha256"]
    table = pd.read_csv(R / "test_scores.csv", float_precision="round_trip")
    parts = pd.read_csv(R / "partitions.csv")
    assert set(table.id) == set(parts.id[parts.validation_fold == 0])
    assert table.id.is_unique and len(table) == result["n"]
    y, s = table.label.to_numpy(), table.score.to_numpy()
    assert np.all((0 <= s) & (s <= 1))
    for key, value in ranking(y, s).items():
        assert value == pytest.approx(result[key])
    assert result["baseline"] == metrics(y, s, .50)
    assert result["selected"] == metrics(y, s, load()["cutoff"])


def test_tracking_export():
    runs = json.loads((R / "mlflow_runs.json").read_text())
    assert len(set(r["id"] for r in runs)) == len(runs) == 5
    assert all(r["status"] == "FINISHED" and r["artifacts"] for r in runs)
    final = runs[-1]
    assert final["id"] == json.loads((R / "heldout.json").read_text())["run_id"]
    for name, sha in final["artifacts"].items():
        path = next(p / name for p in [ROOT, ROOT / "model", R] if (p / name).exists())
        assert digest(path) == sha
