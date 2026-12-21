"""Shared data contract and training-only selection logic for the UCI study."""
from pathlib import Path
import hashlib
import io
import json
import zipfile

import numpy as np
import pandas as pd
from imblearn.over_sampling import RandomOverSampler
from imblearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "protocol.json").read_text())
STATUS = ["PAY_0"] + [f"PAY_{i}" for i in range(2, 7)]
MONEY = ["LIMIT_BAL"] + [f"{name}{i}" for name in ["BILL_AMT", "PAY_AMT"] for i in range(1, 7)]
FEATURES = MONEY + STATUS
TARGET = "default payment next month"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def digest(path):
    return sha(Path(path).read_bytes())


def write(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def dataset():
    path = ROOT / "data/uci350.zip"
    check(digest(path) == CFG["source_sha256"], "Unexpected dataset version")
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("default of credit card clients.xls")
    check(sha(raw) == CFG["workbook_sha256"], "Workbook checksum mismatch")
    frame = pd.read_excel(io.BytesIO(raw), engine="xlrd", header=1)
    check(frame.shape == (30000, 25) and set(frame) == set(FEATURES + CFG["excluded"] + [TARGET]),
          "Unexpected dataset schema")
    check(not frame.isna().any().any(), "Missing data requires a new protocol")
    check(frame.ID.is_unique, "Repeated borrower IDs require grouping before training")
    check(set(frame[TARGET]) == {0, 1}, "Nonbinary target")
    x = frame.set_index("ID")[FEATURES]
    y = frame.set_index("ID")[TARGET]
    groups = x.groupby(FEATURES, sort=False, dropna=False).ngroup().to_numpy()
    return x, y, groups


def folds(y, groups, seed):
    splitter = StratifiedGroupKFold(CFG["n_splits"], shuffle=True, random_state=seed)
    return splitter.split(np.zeros(len(y)), y, groups)


def split(x, y, groups):
    dev, test = next(folds(y, groups, CFG["seed"]))
    check(not set(groups[dev]).intersection(groups[test]), "Profile overlap")
    check(not set(x.index[dev]).intersection(x.index[test]), "ID overlap")
    return dev, test


def pipeline(name):
    check(name in CFG["candidates"], "Unknown model")
    prep = ColumnTransformer([
        ("money", StandardScaler(), MONEY),
        ("status", OneHotEncoder(handle_unknown="ignore", sparse_output=False), STATUS),
    ], remainder="drop").set_output(transform="pandas")
    seed = CFG["seed"]
    sample = RandomOverSampler(sampling_strategy=CFG["oversampling_ratio"],
                               random_state=seed) if name.endswith("_ros") else "passthrough"
    if name.startswith("logistic"):
        clf = LogisticRegression(random_state=seed, **CFG["logistic"])
    else:
        clf = XGBClassifier(random_state=seed, **CFG["xgboost"])
    return Pipeline([("prep", prep), ("sample", sample), ("classifier", clf)])


def metrics(y, scores, cutoff):
    tn, fp, fn, tp = map(int, confusion_matrix(y, scores >= cutoff, labels=[0, 1]).ravel())
    return dict(threshold=float(cutoff), precision=tp / max(tp + fp, 1),
                recall=tp / max(tp + fn, 1), false_positive_rate=fp / max(fp + tn, 1),
                alerts=tp + fp, tn=tn, fp=fp, fn=fn, tp=tp, matrix=[[tn, fp], [fn, tp]])


def ranking(y, scores):
    check(len(y) == len(scores) and np.isfinite(scores).all(), "Bad scores")
    return dict(roc_auc=float(roc_auc_score(y, scores)),
                average_precision=float(average_precision_score(y, scores)))


def choose(y, scores, floor):
    precision, recall, cutoffs = precision_recall_curve(y, scores)
    eligible = np.flatnonzero(precision[:-1] >= floor)
    check(len(eligible) > 0, "No cutoff satisfies the precision floor")
    i = max(eligible, key=lambda j: (recall[j], precision[j], cutoffs[j]))
    return float(cutoffs[i])


def ids_digest(ids):
    return sha(",".join(map(str, sorted(ids))).encode())
