# ML engineering portfolio

I started with a damped spring because I could calculate the exact answer. That gave me a way to check the model twice, first during training in PyTorch and then after exporting it to ONNX and serving it through FastAPI.

[Oscillator study](oscillator-study/) · [Spring Lab](oscillator-platform/) · [Credit default classification](credit-default/) · [k3d patches](k3d-fixes/)

## What the physics term changed

I compared two networks with the same starting weights, training examples and 800 optimizer steps. For one network, I added a loss term that measures how closely the predicted motion follows the spring equation. That model had lower error in all six paired runs. Across 50,000 synthetic test trajectories, mean normalized MSE fell by **8.5%**.

Computing the derivatives made each step more expensive. An equal training time budget would be a separate experiment.

[Read the comparison](oscillator-study/results/Report.md) · [Inspect all 120 runs](oscillator-study/results/runs.csv) · [Verify the results](oscillator-study/README.md#verify-the-supplied-results)

## From one prediction to 120,000 requests

In the [ONNX benchmark](oscillator-study/results/benchmark.json), median latency for one prediction was **0.031 ms**. That timer starts with an array already in memory. The [API test](oscillator-platform/evidence/phase4/RESULTS.md) includes sending the request and reading the response while other requests are in flight.

Two FastAPI pods shared one K3s node. At 200 requests per second for ten minutes, k6 recorded **2.99 ms p95** and zero HTTP errors. The [serving manifest](oscillator-platform/model/manifest.json) links the deployed [model](oscillator-study/results/spring.onnx) to its MLflow run.

![Spring Lab dashboard showing two replicas and 200 requests per second](oscillator-platform/evidence/phase4/target.png)

At 700 requests per second, every response still came back with HTTP 200. The run failed anyway. The load generator hit its 96-user limit and skipped 90 requests before they reached the API. That leaves the server’s capacity at that rate unresolved.

[Inspect the load data](oscillator-platform/evidence/phase4/load.json) · [See the canary rollback](oscillator-platform/evidence/phase4/RESULTS.md#canary-decisions) · [Run Spring Lab](oscillator-platform/README.md#fresh-workstation)

## What a lower credit cutoff costs

I applied two cutoffs to the same XGBoost scores for 6,038 held-out clients. The ROC-AUC stayed at 0.783. At the lower cutoff, recall rose from 35.81% to 72.43%.

| Cutoff | Defaults caught | False positives | Recall | Precision |
| --- | ---: | ---: | ---: | ---: |
| 0.50 | 478 | 242 | 35.81% | 66.39% |
| 0.17452 | 967 | 1,479 | 72.43% | 39.53% |

That works out to **489 more defaults caught and 1,237 more false alarms**. The lower cutoff cleared the 40% precision target on validation data and missed it on the test set. I kept the original cutoff so the test set stayed independent. This study uses one historical cohort and is unsuitable for lending decisions.

[Open the offline report after cloning](credit-default/Credit-study.html) · [Check the held-out counts](credit-default/results/heldout.json) · [Review the data splits](credit-default/results/folds.csv)

## Two k3d edge cases

- [Selector order](k3d-fixes/01-order/change.patch) — An early return after `loadbalancer` silently skipped `server:0` and any invalid selector that followed. The patch keeps scanning and only adds the load balancer once.
- [Escaped delimiters](k3d-fixes/02-escape/change.patch) — A value like `TAG=a\@b` should decode to `TAG=a@b` with no node filter. The tests also cover a literal `@` followed by a real selector.

Both patches passed [local replay](k3d-fixes/replay.log). Neither has been submitted upstream. The [replay instructions](k3d-fixes/README.md#reproduce) specify the k3d revision.

## Development and testing

I used AI assistance during development. All tests ran locally. The [infrastructure tests](oscillator-platform/infra/README.md) used a mock AWS provider. The GitHub Actions workflow is included as source.
