# Phase 3 verification

The local GitOps environment served spring-1.0.0. Application release 1.1.0 was upgraded to 1.1.1 and returned to 1.1.0 by reverting a Git commit. The model remained the same. All evidence is from local execution.

| Check | Observed result | Evidence |
|---|---|---|
| API and container | 17 pytest cases passed, Go client tests passed, valid and invalid HTTP calls checked | [CI extract](ci.txt), [smoke result](verify.txt) |
| Isolation | Non-root user, read-only root filesystem, no extra capabilities, distinct model mount | [Container smoke script](../scripts/docker-smoke.sh), [chart](../charts/oscillator/templates/workload.yaml) |
| Model integrity | Digest matched Phase 2. Deliberate mismatch was rejected | [Negative tests](negative.txt), [final status](final-status.txt) |
| Local S3 simulation | Verified retrieval by version ID while the latest bytes differed | [Artifact](s3-local.json) |
| Local registry | Both image digests scanned with Trivy. No fixable HIGH or CRITICAL findings in this scan | [Scanner summary](trivy.json) |
| Admission and secret handling | Kyverno denied latest and accepted an explicit version. The unrelated age key failed. The reconciled secret matched | [Negative tests](negative.txt) |
| Rollout and revert | Two ready replicas in the final cluster. Flux reported the expected commit | [Final cluster](final-status.txt), [rehearsal](after-drain.log) |
| Offline AWS checks | Terraform validation and two mock-provider tests passed. Three Ansible fixture tasks passed. Workflow lint passed | [Terraform](tf-check.log), [Ansible](ansible-check.log), [actionlint](actions.log) |

## What changed after the first test

The first service-level rehearsal recorded 83 successful readiness probes out of 86. One connection was closed and two requests timed out. After adding a five-second minimum readiness period and an eight-second pre-stop delay, all 117 probes succeeded over 40.88 seconds. The script saw 55 responses from 1.1.0 and 62 from 1.1.1. This short sample tests the readiness endpoint only. It does not establish a production availability or request-rate guarantee.

The rollout log can show a third pod while the retiring replica drains. The separate final status was collected after it exited. Both remaining replicas served the stable image. Earlier GitOps logs preserve previous local commits. The [pre-change](before-drain.log) and [post-change](after-drain.log) runs are separate.

## Limits

No AWS environment was deployed. No hosted CI executed during validation. The scan excludes unfixed vulnerabilities. The test client emitted a Starlette deprecation warning, and the Ansible environment reported a cryptography deprecation warning. The local CI build used a clean checkout of application commit e43cc22. The later changes were launcher, chart, test automation and documentation changes. The original two registry images are identified by their digests in the scanner summary. The source code and ONNX artifact are included, without the training dataset, model store credentials, cluster keys or Docker layers.
