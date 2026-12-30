# Spring Lab · local MLOps platform

The Phase 2 damped-oscillator model runs as a FastAPI service with two replicas on a local K3s cluster. Everything in the working deployment stays on this computer. The lab uses a local Git repository, an OCI registry and a private Moto instance for S3 API tests.

**[Open Spring Lab](http://127.0.0.1:18514/)** · [API reference](http://127.0.0.1:18514/docs) · [Readiness](http://127.0.0.1:18514/ready) · [Prometheus metrics](http://127.0.0.1:18514/metrics)

**[Grafana](http://127.0.0.1:18515/d/spring-ops/spring-lab)** · [Local issues](http://127.0.0.1:18517/) · [Prometheus](http://127.0.0.1:18516/) · [Alertmanager](http://127.0.0.1:18518/)

See the [Phase 4 results](evidence/phase4/RESULTS.md) and [monitoring runbook](monitoring/README.md). The dashboard shows live data. After the tests finish, idle charts are expected.

## On this Windows computer

From this folder in PowerShell, run `./Start-Lab.ps1` to start the provisioned lab. Wait for the readiness message, then open Spring Lab. To stop the lab and release its compute resources, run `./Stop-Lab.ps1`. The stop command keeps the data and cluster for reuse. Use `wsl.exe -d Ubuntu -- bash scripts/labctl.sh status` to inspect the cluster. If startup fails, check start.log and start-errors.log, then confirm Ubuntu, systemd and Docker are running. Cold starts can take several minutes.

The start command keeps a local WSL session alive. Windows sleep, a reboot, shutting down WSL or moving this folder can interrupt service. Start the lab again after a reboot. The deployment uses a single machine. Two pods share one Kubernetes node.

## Try a prediction

Use the sliders to request 241 predictions per curve. Moving the time cursor inspects those points without triggering another API call. The displayed batch time measures a browser round trip, including network and serialization. It differs from Phase 2 CPU inference timings.

```powershell
$body = @{time_s=1.25; damping_ratio=0.2; omega_rad_s=1.4} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18514/predict' -ContentType 'application/json' -Body $body
```

At this point the reference inference is approximately 0.038194 m and −1.008581 m/s. The prediction model is spring-1.0.0, selected from MLflow run 8ead1b638f54465aa3a4c7438f924d78. Releases 1.2.0 and 1.2.1 exercise image rollout while keeping this exact model. The second release changes image metadata and its release marker. It does not introduce new weights.

| Endpoint | Contract |
|---|---|
| GET /health | Process liveness |
| GET /ready | Readiness, serving release, model version, checksum and MLflow run |
| POST /predict | One JSON object with time_s, damping_ratio and omega_rad_s |
| POST /predict/batch | An object with a points array of 1 to 1,024 objects |
| GET /metrics | Per-replica request counts, latency buckets and damping distribution |

The approved synthetic domain spans 0–6 seconds, damping ratios of 0.05–0.45 and natural angular frequencies of 0.8–1.8 rad/s. The model assumes a spring released at 1 m displacement from rest. Out-of-range values return HTTP 422. The service checks the artifact digest, tensor contract and initial condition at startup.

## How the local deployment works

1. The Docker build uses a pinned Python image, pinned inference libraries and a non-root user. Unit and integration tests cover batch boundaries, corrupted artifacts, predictions compared with ONNX Runtime, SQL and the API. A Go client checks response format, status and model version.
2. The local CI script checks the model, runs Go and Python tests, lints and renders Helm, exercises the container and scans two images with Trivy. The gate covers fixable HIGH and CRITICAL vulnerabilities. It does not establish the absence of other findings.
3. K3s runs inside Docker through k3d. A local registry serves the image tags on 127.0.0.1:15050. Moto runs with no external network. The artifact test stores a version, replaces the latest object with invalid content, recovers the correct version by ID and verifies the SHA-256. A small immutable ConfigMap mounts the retrieved ONNX file read-only. This method suits the 14.6 KB artifact. The API reads the mounted file and needs no object-store credentials.
4. Flux reads a dedicated, read-only Git HTTP bridge on the private Docker network. Its repository contains the Helm chart, the local release and an encrypted dummy secret. The checked-out application source in this folder is separate. Changing a source file here does not automatically publish it. The lab actively reconciles the GitOps repository under the private WSL runtime directory.
5. The Flux Kustomization decrypts the sample with SOPS and age. The test checks that an unrelated key cannot decrypt it. Kyverno denies application pods with unversioned or latest images. The lab uses explicit tags and records the resolved digests. The optional AWS manifest uses a digest. Kyverno admission tests use server-side dry runs.
6. A loopback-only TCP relay reaches the Kubernetes Service on the k3d node. No host NodePort is published. An eight-second shutdown delay and five-second minimum readiness period protect rolling updates. A Git revert demonstrates rollback. Argo Rollouts separately demonstrates promotion and automatic rollback in the isolated spring-canary namespace. Routine Flux releases remain rolling updates.

## Recheck the installed lab

In Ubuntu WSL, from this source directory, use the following commands. The rehearsal temporarily upgrades the local application and reverts the commit. Run it only when 1.2.0 is active. Use one rehearsal at a time.

```bash
export D=/var/tmp/osc-phase3-9302
export PATH="$D/bin:$PATH" KUBECONFIG="$D/kubeconfig" LAB="$D/lab" GOCACHE="$D/gocache"
bash scripts/labctl.sh verify
python3 scripts/rehearse.py
bash scripts/labctl.sh status
```

Run `bash scripts/ci.sh` for a new build. Set TRIVY_CACHE_DIR to the trivy-cache directory under D to reuse the local database. The build can download dependencies. The included workflow is an optional GitHub Actions definition and was linted locally. The workflow is included as source under the project subdirectory. The recorded tests ran locally. No remote workflow or AWS deployment ran. Do not treat the offline checks as a successful cloud deployment.

## Fresh workstation

Use a dedicated Linux x86-64 Docker host or Ubuntu WSL2 with systemd and a working user service manager. The toolchain used here included Docker 29.9.2, k3d 5.9.0, kubectl 1.37.4, Helm 4.3.3, Flux 2.10.2, SOPS 3.13.3, age 1.4.0, Trivy 0.77.0, Git, Go 1.27.5, Bash, Python 3.11+, PyYAML and curl. Docker and Kubernetes images and dependencies require internet access on first build. This repository excludes binaries for these tools, Docker caches, kubeconfigs, Terraform state and private keys.

With the tools on PATH, run `bash scripts/bootstrap.sh` once, then `bash scripts/labctl.sh start` and leave that terminal open. The bootstrap script consolidates the steps used to build this lab. This machine was built in stages. A second new machine has not been tested. The local source bridge is designed for an isolated lab, without public authentication or TLS. The application and registry are intended for loopback access only. Use demo data only.

For a simpler container-only smoke test after installing Docker and Python, run `bash scripts/docker-smoke.sh`. It creates a temporary local container, sends valid and invalid requests and removes the container. To collect optional request analytics on a standalone instance, set REQUEST_DB to a writable SQLite path. The two SQL queries in sql/analytics.sql calculate hourly errors and per-request displacement bins. The K3s replicas leave the database disabled by default.

## Scope and evidence

This AI-assisted project serves a synthetic oscillator. Evidence in this folder is from the machine used to build it. GitOps commit IDs identify commits in the private lab repository. A clean source build can have a different OCI index digest because Docker embeds build provenance. The original top-level evidence covers Phase 3. See evidence/phase4 for the current release and tests.

The optional Terraform, Ansible and GitHub configuration is described in [infra/README.md](infra/README.md). The local lab does not require cloud credentials. All Phase 4 alert delivery and load testing run locally.
