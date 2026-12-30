# Damped oscillator PINN study

[Research report](results/Report.md) · [Held-out metrics](results/heldout.csv) · [Training runs](results/runs.csv) · [Validation ranking](results/validation.csv)

![Measured oscillator results](results/Study.png)

## Does the spring equation help?

A spring has a closed-form solution, so I can check a network’s predictions at any point along its path. Both networks start at the same displacement and velocity. Both take time, damping ratio and natural angular frequency as inputs.

The difference is in the loss. The supervised model learns from the labeled examples. The physics-informed model also pays a penalty when the predicted motion violates the differential equation between samples. I matched the starting weights, architecture, minibatches and optimizer steps across each pair. Computing the extra derivatives takes time, so equal step counts still leave a difference in training cost.

## Inspect the study

- Open results/Report.md for the interpretation and limitations. Read results/data.json and cases.csv for split counts and exact simulation IDs. The cases are synthetic trajectories from a closed-form solution.
- results/runs.csv links each training configuration to its MLflow ID, validation score and checkpoint hash. The local MLflow store contains one experiment with 24 supervised and 96 physics-informed runs. Each has its config, weights and curve. The redundant results/runs directory allows direct PyTorch loading without a tracking server.
- results/selection.json records the validation-only choice, including the representative used for deployment-format testing. results/heldout.csv lists one row per evaluated model. results/metrics.json reports six-seed means and sample standard deviations. The reported R² values pool time points within each model. These 32 points per trajectory are correlated.
- results/spring.onnx takes a float32 matrix of shape [N,3] named t_zeta_omega. Columns are seconds, damping ratio and natural frequency in rad/s. The output x_v has columns displacement in metres and velocity in m/s. Use only the domain defined in config.json. See results/timings.csv for raw alternating calls and results/benchmark.json for summary and parity.
- results/replay.json compares the two representative retrains. results/replication.csv records every grid replay. Neither replay adds duplicate MLflow runs.

## Verify the supplied results

Use Python 3.12 on 64-bit Windows with a CPU. Use a short writable path. From the oscillator-study directory, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest -v test_spring
.\.venv\Scripts\python.exe -B verify.py
```

The verification script validates every MLflow record, recreates the data manifest, retrains two models and checks ONNX predictions against PyTorch. It updates local paths using relocate.py. Absolute paths and machine usernames in the distributed MLflow metadata were replaced for portability. Original run IDs, training results and model artifacts are retained. Use a working copy to preserve the original package.

## Reproduce the full study

Make a separate folder containing the top-level Python files, config.json and the requirements files. Start there with no results directory. Create the environment as above and run the following commands.

```powershell
.\.venv\Scripts\python.exe reproduce.py
.\.venv\Scripts\python.exe replay_all.py
.\.venv\Scripts\python.exe replay_all.py --combine
```

Use the environment’s Python executable for all three commands. The first command creates a new local MLflow experiment, selects the architecture with validation only, evaluates held-out cases, exports and checks the ONNX file, benchmarks it, reruns the representative models and generates the report. The last two commands retrain every configuration and consolidate the audit. To run one trial in a clean directory, use python train.py --only run102. Run IDs, elapsed times, serialized file digests and hardware-dependent timings can differ. Do not compare timing from a busy machine to an idle one as if these were controlled repetitions.

The reproducibility checks assume unchanged input bytes. Preserve config.json, spring.py and train.py line endings. Use requirements.txt for the direct dependencies and requirements-lock.txt for the clean verification environment. MLflow uses the local file store with explicit opt-in in train.py. No web service, login, GPU or cloud account is required.

## What the test covers

The test trajectories come from the same parameter ranges as the training data. The results leave three questions open. How well would the model handle noisy measurements, a real spring or a damping ratio outside the training range?
