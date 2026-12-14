#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
D=${OSC_HOME:-/var/tmp/osc-phase3-9302}
export KUBECONFIG="$D/kubeconfig" PATH="$D/bin:$PATH"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
for ns in spring-monitor spring-canary; do
  kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
done
if ! kubectl -n spring-monitor get secret grafana-login >/dev/null 2>&1; then
  python3 -c 'import secrets;print(secrets.token_urlsafe(36),end="")' | kubectl -n spring-monitor create secret generic grafana-login --from-file=password=/dev/stdin
fi
python3 monitoring/stack.py | kubectl apply -f -
for svc in tickets prometheus alertmanager loki grafana; do
  kubectl rollout status deployment/$svc -n spring-monitor --timeout=180s
done
