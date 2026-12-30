# Damped oscillator | PINN vs supervised network

## Finding

The PINN had **8.5% lower mean normalized test MSE** than its architecture-matched supervised control. It had lower error in 6 of 6 paired seeds. The physics term adds computation per training step. This comparison fixes the optimization steps and labeled examples, without equalizing compute time.

## Held-out results

Each model saw the same 50,000 distinct synthetic test trajectories spanning 1.6 million time points. Values are means across six training seeds with sample standard deviations. R² pools the time points within each run. The seeds measure training variability on one fixed split.

| Model | Position R² | Position MAE (m) | Velocity R² | Velocity MAE (m/s) | Normalized MSE |
|---|---:|---:|---:|---:|---:|
| Selected supervised MLP | 0.999389 ± 0.000176 | 0.007341 ± 0.000878 | 0.999171 ± 0.000190 | 0.008959 ± 0.001078 | 0.000107 ± 0.000023 |
| Selected PINN | 0.999409 ± 0.000168 | 0.007215 ± 0.000805 | 0.999277 ± 0.000114 | 0.008017 ± 0.000636 | 0.000098 ± 0.000019 |

The selected MLP is also the matched control. The control uses the same six runs as the selected baseline.

## Study design

The system obeys x″ + 2ζωx′ + ω²x = 0, starting at 1 m displacement and zero velocity. Independent draws cover damping ratios from 0.05 to 0.45 and natural angular frequencies from 0.8 to 1.8 rad/s. The underdamped analytical solution supplies the labels at 32 times over 0–6 seconds. An independent numerical integration check covers nine parameter pairs.

The split contains 20,000 training, 5,000 validation and 50,000 test cases. Every time point from one case remains in the same split. All 75,000 float32 parameter pairs are distinct. Training draws random mini-batches from 640,000 available labeled rows. Held-out parameters come from the same distribution. The study does not establish extrapolation or physical measurement accuracy.

Both networks use two tanh layers, sinusoidal phase features and the same exact initial conditions. The interaction variant adds ζ times phase. For phase q = ωt and scaled velocity u = v/ω, the PINN adds squared residuals of dx/dq − u and du/dq + 2ζu + x at random continuous times. The supervised control uses zero residual weight. Normalized MSE averages the squared errors of x and u.

One MLflow experiment contains 120 completed training runs. The grid crosses two widths, two feature sets, five loss weights (including zero) and six seeds. Each run takes 800 Adam steps. The first 512 validation cases select the checkpoint every 200 steps. Mean MSE on the full validation set across seeds selects each family. Test results were computed after locking the selection.

- Supervised selection used width 48 and interaction features. Validation MSE was 0.0001101.
- PINN selection used width 48, interaction features and weight 0.1. Validation MSE was 0.0001011.
- For export, run102 ranked third of six by validation error in its group. The test table covers all six seeds, while the runtime comparison uses this single model.

## CPU inference

The benchmark uses Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, one CPU thread and float32 inputs. Both calls begin and end with in-memory NumPy arrays. Model loading, network transport and file I/O are excluded. Each runtime gets 100 warm-ups and 1,000 timed calls per batch size in alternating order. The ratio divides PyTorch median time by ONNX Runtime median time.

| Batch | Torch p50 (ms) | Torch p95 (ms) | ONNX p50 (ms) | ONNX p95 (ms) | Median ratio |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.10210 | 0.22951 | 0.03090 | 0.07713 | 3.30× |
| 32 | 0.11870 | 0.32036 | 0.04315 | 0.12053 | 2.75× |
| 256 | 0.17110 | 0.32043 | 0.09640 | 0.16200 | 1.77× |
| 1024 | 0.35895 | 0.62590 | 0.26870 | 0.39591 | 1.34× |

Maximum absolute differences over all 1,600,000 test rows were 8.34e-07 m and 8.64e-07 m/s. Both were below the preset 1e-5 tolerance. Timing depends on machine load, hardware and software versions.

## Reproduction and scope

Representative models run100 and run102 were trained again. Maximum absolute parameter differences were 0 and 0. The included verification script also checks the run IDs, logged metrics, checkpoint digests and ONNX predictions.

This computational study used AI assistance. The results describe only the synthetic oscillator. No real-world validation or production deployment is claimed.

All 120 original configurations were independently retrained on the same machine with identical weights, checkpoint selections, training curves and validation scores. See replication.csv. Replays are excluded from the MLflow count.
