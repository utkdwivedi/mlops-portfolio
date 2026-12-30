# Operating Spring Lab

Open [Grafana](http://127.0.0.1:18515/d/spring-ops/spring-lab) for the last 30 minutes. Check [local issues](http://127.0.0.1:18517/) for alert history, [Prometheus](http://127.0.0.1:18516/) for rule health and [Alertmanager](http://127.0.0.1:18518/) for active alerts. The [dashboard export](grafana/spring.json) uses provisioned Prometheus and Loki data sources.

Use Start-Lab.ps1 and Stop-Lab.ps1 from PowerShell. Local volumes survive stopping the lab. Deleting the cluster can lose them. Keep the unauthenticated loopback and Docker network endpoints private and use synthetic data.

## Trace failures

Copy the X-Request-ID response header. In Grafana Explore, select Loki, narrow the time range and replace the example ID in this query.

```logql
{app="oscillator",scope="stable"} |= "PUT_REQUEST_ID_HERE"
```

Logs contain status, path, model version, point count and elapsed milliseconds. Request IDs stay out of stream labels. Raw inputs and response bodies stay out of Loki. A bounded background queue retries delivery up to three attempts. Abrupt process death can discard buffered records. Loki targets 72 hours of history. Prometheus retains up to seven days or 800 MB. There is no off-host failover.

## Review drift

[reference.json](../model/reference.json) counts 20,000 synthetic Phase 2 training cases once each. Run `python3 monitoring/reference.py /path/to/cases.csv` to reproduce it from the original checksum-verified CSV. Serving uses only the aggregate.

Each API replica accumulates disjoint windows of 256 accepted points including individual points in batches. Eight equal-width bins cover damping ratios from 0.05 through 0.45. Internal boundaries belong to the lower bin. Add 0.5 to every bin and divide by that distribution's total plus 4. For observed proportions p and reference proportions q, population stability index (PSI) is the sum of (p − q) × ln(p / q).

Every three seconds the rule checks the highest latest PSI across replicas. It ignores windows older than five minutes and requires PSI above 0.25 for nine seconds. This threshold was chosen for the lab and has no production calibration. Short shifts between scrapes may be missed. Pod restarts reset partial windows. An explorer curve contains 241 correlated points at fixed damping, so normal interactive use can also trigger an alert. Check the client mix and compare predictions against analytic solutions or labeled outcomes before retraining. Drift alone says nothing conclusive about accuracy. An expired window can also clear the alert.

Alertmanager sends webhooks to a cluster-internal receiver. Each SQLite issue is keyed by fingerprint and start time. Retries increment the delivery count. Late firing retries cannot reopen a resolved issue. The read-only view lists the latest 100 issues. No training starts automatically.

## Respond to alerts

| Signal | First checks |
|---|---|
| Fewer than two scrape targets for 90 seconds | Compare Kubernetes readiness, pod events and scrape health. Inspect model verification. |
| Over 1% server errors for 30 seconds | Check recent releases, log IDs and model readiness. Diagnose 422 validation failures separately. |
| Estimated server p95 above 120 ms for 30 seconds | Compare batch sizes, CPU and pod load with client timings. Server histograms exclude the network. |
| Dropped logs | Inspect Loki readiness, disk capacity and worker restarts. Check oscillator_dropped_logs_total. |
| Damping shift | Check window timestamps, client mix and measured model errors. |

If the dashboard is unavailable, use `bash scripts/labctl.sh status`. This lab cannot send an external page when its host is down.

## Repeat the tests in Ubuntu WSL

From the source directory, run one test at a time. Drills replace their matching JSON reports. Save a copy first to keep prior results.

```bash
export D=/var/tmp/osc-phase3-9302
export PATH="$D/bin:$PATH" KUBECONFIG="$D/kubeconfig" LAB="$D/lab"
python3 -m unittest discover -s monitoring/tests -v
bash scripts/labctl.sh verify
python3 monitoring/drill.py
bash scripts/canary.sh
bash scripts/load.sh 100 15 warmup2
bash scripts/load.sh 200 600 target2
python3 monitoring/report.py
```

Verification traces a deliberate 422 in Loki. The drift drill needs an otherwise idle API. It sends 24 batches of 256 points at each stage, balanced, concentrated at 0.44, then balanced again. It waits for an actual webhook, replays one retry through a local port-forward and verifies recovery. See [drift evidence](../evidence/phase4/drift.json).

The canary script uses a namespaced Argo Rollouts controller. Only the exercise image includes fault injection. A separate Service routes new connections across five pods, one candidate and four stable. After 18 seconds, Argo samples the candidate revision's cumulative 5xx fraction via Prometheus three times at five-second intervals. A unique revision per trial separates counters. Missing data, fewer than eight observations or any result at or above 1% blocks promotion. The script verifies traffic and replicas before removing the exercise. See [analysis and events](../evidence/phase4/canary.json). If interrupted, inspect `kubectl -n spring-canary get rollout,analysisruns,rs`. A rerun replaces only the named exercise. Routine Flux releases still use rolling updates.

A separate k6 container reaches the API through the private Kubernetes NodePort on the same host. This excludes the Windows bridge. k6 usage reporting is disabled. Each run needs a new name. See [load.js](load.js) for the payload and criteria. Raw samples remain under $D/p4/runs. The report script verifies counts and recomputes percentiles before exporting a ZIP beside the source folder.

Run `bash scripts/monitor.sh` to apply changed panels or rules locally. Fresh installations download pinned public dependencies. The installed lab has the images and controller manifests cached. No cloud account is required.

## After a restart

Expect temporary downtime during a complete cluster restart. Prometheus uses a 15-second instant query lookback so samples from retired pods age out after five missed scrapes. Historical range data remains available. Run `python3 monitoring/persistence.py` after repeating a benchmark named target, running the drift drill and restarting the lab. It compares the evidence in this checkout against local historical data and the new pod names. The check needs the original drill records within the retention window.
