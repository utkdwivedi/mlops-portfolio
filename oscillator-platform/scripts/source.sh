#!/usr/bin/env bash
set -euo pipefail
: "${REPO_URL:?provide the Git URL}"
: "${PROFILE:?local or aws}"
[[ "$PROFILE" == local || "$PROFILE" == aws ]]
auth=""
if [[ $PROFILE == aws ]]; then
  [[ "$REPO_URL" =~ ^https://github.com/[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+$ ]]
  auth="secretRef: {name: oscillator-git}"
else
  [[ "$REPO_URL" =~ ^http://[0-9.]+:19418/lab.git$ ]]
fi
kubectl apply -f - <<EOF
apiVersion: source.toolkit.fluxcd.io/v1
kind: GitRepository
metadata: {name: oscillator, namespace: flux-system}
spec:
  interval: 30s
  url: $REPO_URL
  ref: {branch: main}
  $auth
---
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata: {name: oscillator, namespace: flux-system}
spec:
  interval: 30s
  path: ./gitops/$PROFILE
  prune: true
  sourceRef: {kind: GitRepository, name: oscillator}
  decryption:
    provider: sops
    secretRef: {name: oscillator-age}
EOF
