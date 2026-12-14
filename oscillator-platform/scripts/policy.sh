#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
kubectl apply -f gitops/policies/restrict.yaml
for i in {1..40}; do
  if ! msg=$(kubectl create --dry-run=server -f gitops/policies/negative.yaml 2>&1) && grep -Fq 'Oscillator needs explicit' <<<"$msg"; then
    echo "$msg"
    sed 's/:latest/:1.0.0/' gitops/policies/negative.yaml | kubectl create --dry-run=server -f -
    exit 0
  fi
  sleep 2
done
echo "$msg" >&2
exit 1
