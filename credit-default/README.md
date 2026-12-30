# Credit default prediction · Phase 5

[Open the offline report](Credit-study.html) to compare the frozen test results, explore thresholds on development scores and inspect the four models. Open the HTML directly in a browser. It has no network dependencies. The report contains aggregated values only.

This is an AI-assisted portfolio experiment on one historical cohort. It is unsuitable for lending decisions. The pipeline returns a research score. It has no verified probability calibration, prospective validation, fairness assessment or business cost model.

## What the experiment found

A single XGBoost model ranked 6,038 held-out clients with **ROC-AUC 0.7834** and average precision **0.5551**. Of those clients, 1,335 defaulted (22.1%). Moving from 0.50 to the frozen cutoff caught 489 additional defaults and produced 1,237 additional false positives. The model and score vector stayed fixed. Thresholds change classifications and leave ranking metrics unchanged.

| Held-out outcome | 0.50 | 0.17452091 |
|---|---:|---:|
| Recall | 35.81% | 72.43% |
| Precision | 66.39% | 39.53% |
| False positive rate | 5.15% | 31.45% |
| Total flagged | 720 | 2,446 |
| True negatives | 4,461 | 3,224 |
| False positives | 242 | 1,479 |
| False negatives | 857 | 368 |
| True positives | 478 | 967 |

**The 40% validation precision floor was missed on the test set.** The selected cutoff just met the rule on pooled out-of-fold predictions (40.002% precision, 71.48% recall). The predetermined floor is an educational constraint. It means aiming for at least four true defaults per ten flags on validation. It implies no acceptable real-world trade-off. Refitting a threshold on the holdout would compromise that evaluation.

The [uncertainty estimates](results/uncertainty.json) use 1,000 percentile bootstrap draws of entire held-out financial profiles. Approximate 95% intervals were 0.769–0.797 for ROC-AUC, 69.7–74.9% for recall and 37.6–41.5% for precision at the selected cutoff. These estimates hold the trained model and cutoffs fixed. They omit variation in training, model selection and future cohorts.

## How the data was protected from leakage

1. The [source and license](data/SOURCE.md) document the original UCI data, attribution and prediction time. The input contains one row per unique client ID. Only financial information available through September 2005 enters the model. The positive label means default in the following month. The code fails on repeated IDs, missing values or a changed snapshot.
2. Removing identifiers and demographics leaves 19 fields and 29,183 distinct financial profiles. A group is an exact match on all 19 fields. This conservatively keeps even distinct clients with identical inputs together. The first of five shuffled stratified group folds was held out. The remaining 23,962 clients formed the development set. This is a within-cohort comparison. The data cannot test performance in later periods.
3. All candidates shared five development folds. Each pipeline fit scaling and categorical encoding on its training rows, then optionally applied RandomOverSampler at a 0.60 minority-to-majority ratio, then fit the classifier. Unseen status categories are ignored by the encoder. The example scoring interface rejects unknown codes. The [20 fold audits](results/folds.csv) preserve ID fingerprints, training and sampling counts, and checks against validation and test IDs. In [partitions.csv](results/partitions.csv), fold zero denotes the holdout.
4. The winner had the highest unweighted mean of the five validation average precision scores. The cutoff maximized recall under the validation precision constraint using only that winner's out-of-fold scores. Ties favored higher precision, then a higher cutoff. [Protocol](protocol.json) and [selection record](results/selection.json) give parameters and seeds.

| Candidate | Mean average precision | Mean ROC-AUC |
|---|---:|---:|
| Logistic regression | 0.5423 | 0.7687 |
| Logistic regression with oversampling | 0.5407 | 0.7685 |
| XGBoost | **0.5577** | **0.7813** |
| XGBoost with oversampling | 0.5556 | 0.7797 |

5. The winning pipeline was fitted once on all development rows. Reloading produced exactly the same probabilities for every development row. The [freeze record](model/freeze.json) captures the preprocessing schema, code, model and split hashes. The original [test report](results/heldout.json) uses one pass over the holdout. Both confusion matrices are ordered as actual classes 0 and 1 by predicted classes 0 and 1. The tests recompute them from the same saved numbers.
6. Local MLflow recorded four candidate runs and a frozen evaluation. [The portable run export](results/mlflow_runs.json) contains five completed run IDs, parameters, metrics and artifact hashes. The original filesystem backend lives in .tracking in the working copy and is excluded from this repository because it contains machine-specific paths. The pinned MLflow version warns that this backend is being deprecated. It worked for this study.

## Run on this computer

Use PowerShell in this folder after setting up .venv as described below. No external service or credentials are needed.

```powershell
.\Local.ps1 report
.\Local.ps1 score
.\Local.ps1 test
.\Local.ps1 replay
.\Local.ps1 rebuild-report
```

The score command reads [a synthetic example](example.json). The [bundle](model/credit.joblib) includes preprocessing, estimator, cutoff, feature schema and version. Load only trusted joblib files. The digest detects accidental changes relative to this copy of the manifest. The example uses no personal data.

Replay trains in a temporary directory, checks the split, all development predictions, fold audits and threshold against the originals, and discards the temporary run. It never invokes held-out evaluation. The report command only opens the self-contained HTML. Rebuilding it reads cached results.

## Fresh installation and reproduction

The tested environment was Windows x64 with Python 3.12.10. Use PowerShell in the credit-default folder. Installing dependencies may require a public package download. Place the [original UCI ZIP](data/SOURCE.md) at data/uci350.zip before training, replay or full testing. Scoring and the saved evaluation work without the raw data. No training command downloads data or uploads metrics.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip check
.\Local.ps1 test
.\Local.ps1 replay
```

For a full independent reproduction, start with an empty directory and copy the data, src and tests folders, protocol.json, pytest.ini, example.json, requirements.txt and requirements.lock into it. Point Python at the prepared environment. Run the following commands there. The training and evaluation scripts refuse to overwrite completed evidence. A new run on the same snapshot is a reproduction of this split and carries no additional independent test evidence.

```powershell
python src/train.py
python -m pytest tests/test_training.py
python src/evaluate.py
python src/report.py
python -m pytest
python src/score.py
```

