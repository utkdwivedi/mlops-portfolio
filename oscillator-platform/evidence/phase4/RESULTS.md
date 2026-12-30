# Spring Lab · Phase 4 verification

**The two-replica oscillator service completed all 120,000 scheduled predictions in ten minutes.** The client measured a p95 of 2.9947 ms, with zero HTTP errors, invalid responses or missed iterations. The lab also detected a synthetic shift, delivered one issue and automatically removed a faulty canary in a separate namespace.

[Open Grafana locally](http://127.0.0.1:18515/d/spring-ops/spring-lab) · [Issue history](http://127.0.0.1:18517/) · [Repeat the tests](../../monitoring/README.md) · [Dashboard JSON](../../monitoring/grafana/spring.json)

## Client measurements

| Stage | Seconds | Requested /s | Actual /s | Requests | Dropped | p50 ms | p95 ms | p99 ms | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Warm-up | 15 | 100 | 100.0420 | 1,501 | 0 | 2.0823 | 2.5407 | 3.1695 | Pass |
| Sustained | 600 | 200 | 199.9995 | 120,000 | 0 | 2.0126 | 2.9947 | 4.0005 | Pass |
| Short probe | 30 | 400 | 399.9936 | 12,001 | 0 | 1.8928 | 2.9781 | 4.8443 | Pass |
| Short probe | 30 | 700 | 696.9422 | 20,910 | 90 | 3.2468 | 99.9744 | 136.6819 | Fail |
| Short probe | 30 | 550 | 549.9702 | 16,501 | 0 | 1.7753 | 3.4474 | 5.4965 | Pass |

Every issued request returned HTTP 200 and passed the version, shape and finite-number checks. The acceptance criteria were p95 below 120 ms, fewer than 0.1% HTTP failures, over 99.9% valid checks and no dropped iterations. The 700/s probe hit the 96 virtual-user limit. Its 90 missing iterations never reached the server. This does not isolate the bottleneck. The highest passing 30-second setting was 550/s. Only the 200/s setting ran for ten minutes. The run measures a specific local setup and establishes no production capacity limit.

**Environment.** Intel Core i5-12450H, 12 logical CPUs and 7.62 GiB available to WSL2. Single-node k3d/K3s with two serving pods, each limited to one CPU and 384 MiB. A separate Docker container running k6 on the same host sent individual HTTP POST requests through the private NodePort. The [payload generator](../../monitoring/load.js) varies time, damping and angular frequency deterministically. Each request contains one point. Browser batches, internet latency and Windows forwarding are outside this test. The canary exercise ran concurrently on the same machine with a different Service. All traffic was synthetic.

k6 measures sending, waiting and receiving. It reports the achieved rate over its measured run time. The scheduled ten-minute interval contains exactly 200 requests per second on average. Some short runs include a boundary iteration. Grafana instead estimates server processing time over 30-second windows using histogram buckets. [Verified sample counts, percentiles and archive digest](load.json) correspond to Oscillator-load-evidence.zip.

![Live dashboard near the end of the ten-minute run](target.png)

## Drift and logs

The [training histogram](../../model/reference.json) uses 20,000 cases. Each phase supplied 6,144 synthetic points. The largest PSI across the two pods moved from 0.00028 to 5.41187 and back to 0.00028. The 0.25 threshold was breached long enough for Prometheus and Alertmanager to deliver a local review issue. A replay of the notification increased the delivery count without opening another issue. Restoring balanced inputs resolved issue 1. The third delivery was the resolution. No model was retrained.

A deliberate out-of-domain request produced HTTP 422. The test found the same request ID in Loki using Grafana's proxy. [Read the recorded event and webhook history](drift.json). The input shift demonstrates detection only. It does not establish an accuracy loss.

![Dashboard during the transition from drift recovery to the short probes](dashboard.png)

## Canary decisions

The controller used one candidate among five replicas in a dedicated Service. During the measured healthy canary window 93 of 489 requests reached the candidate. Argo promoted it after three successful Prometheus checks. The next candidate deliberately returned 503 on 71 of 319 requests in the measured canary window. Argo aborted the release and restored five healthy replicas with zero faulty replicas. All 100 follow-up requests returned HTTP 200 from the promoted healthy build before cleanup. These are synthetic test failures, excluded from the k6 endpoint.

An [initial run](initial-canary.txt) detected one connection error during turnover. The exercise now waits six seconds before shutdown. The [repeat run](canary.json) recorded no transport failures. Its full traffic counts also include transitions outside the measured canary windows. The stable Flux service uses rolling updates. The canary demonstration is isolated from normal users.

## Scope

All testing, artifacts and issue delivery stayed local. The [release record](release.json) ties the serving image to its local GitOps commit. The two application image scans reported zero fixable high or critical findings under the configured Trivy filter. No security claim is made about other severities or third-party monitoring images. The app tests passed with one Starlette test-client deprecation warning. This is an AI-assisted, single-host lab with synthetic data.

## Restart and persistence

The first restart exposed an earlier launcher holding a lock after shutdown. The scripts now synchronize startup and shutdown. A full stop followed immediately by a start succeeded without intervention. Prometheus initially counted historical samples from retired pods after the restarts. Setting the instant query lookback to 15 seconds, five scrape intervals, brought the displayed count back to the two live replicas.

The [persistence check](restart.json) confirmed new pod names, all ten provisioned panels, the original Loki request ID, the resolved issue and a historical 200 requests/s sample from midway through the benchmark. The application smoke test, policy checks and monitoring queries passed after recovery.
