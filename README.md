# ML engineering portfolio

A physics-informed oscillator model, a Kubernetes serving lab, a credit classification study and two k3d bug fixes. The projects used AI-assisted development and local testing.

I worked on these projects throughout **December 2026** and brought them together in this repository on [December 30](https://github.com/utkdwivedi/mlops-portfolio/commit/694a155ac29057faf1a7d8ace2d4fa6ff61489d4).

## Projects

| Project | Implementation | Evidence |
| --- | --- | --- |
| [Spring Lab](oscillator-platform/) | FastAPI, ONNX Runtime, K3s, Helm and Flux with Prometheus, Grafana, Loki and Alertmanager | [Load, drift and rollback tests](oscillator-platform/evidence/phase4/RESULTS.md) |
| [Damped oscillator](oscillator-study/) | Matched PyTorch networks with and without a physics penalty, 120 MLflow runs and an ONNX export | [Held-out results](oscillator-study/results/Report.md) and [benchmark](oscillator-study/results/benchmark.json) |
| [Credit default classification](credit-default/) | Logistic regression and XGBoost on grouped folds with a validation-selected threshold | [Fold audits](credit-default/results/folds.csv) and [held-out confusion matrices](credit-default/results/heldout.json) |
| [k3d fixes](k3d-fixes/) | Two Go patches covering selector order and escaped delimiters | [Local replay log](k3d-fixes/replay.log) |

## From training to inference

The oscillator study uses the analytical solution of a damped spring to generate labels. Adding a physics penalty reduced mean normalized test MSE by **8.5%** across six paired seeds on 50,000 synthetic test trajectories. Each run used the same number of optimization steps. The extra derivative calculations increased the cost per step.

One validation-selected run supplied the [ONNX model](oscillator-study/results/spring.onnx). Its digest and MLflow run ID appear in the [serving manifest](oscillator-platform/model/manifest.json). Spring Lab loaded the model in two API pods on one K3s node. A local k6 client completed **120,000 requests in ten minutes** at 2.99 ms p95 with no HTTP errors. A separate 30-second probe at 700 requests per second missed 90 scheduled iterations.

![Spring Lab dashboard during the recorded 200 requests per second run](oscillator-platform/evidence/phase4/target.png)

## Classification trade-off

On 6,038 held-out records, XGBoost achieved a ROC-AUC of 0.783. Lowering the threshold from 0.50 to approximately 0.17452 caught 489 more defaults and added 1,237 false positives. Precision fell to 39.53%, below the 40% development target. This historical study is unsuitable for lending decisions.

## Reproduction

Each project directory contains its own setup and test instructions. Start with the [oscillator verification steps](oscillator-study/README.md) or open the [credit report](credit-default/Credit-study.html) locally after cloning. The credit training pipeline and Go replay require the original third-party inputs documented in their respective directories. The trained artifacts and test evidence are included.

The [infrastructure tests](oscillator-platform/infra/README.md) used a mock AWS provider. The GitHub Actions definition is stored inside the platform folder as source. No hosted workflow or cloud deployment is required. The k3d patches remain unsubmitted upstream.
