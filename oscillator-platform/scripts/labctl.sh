#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
D=${OSC_HOME:-/var/tmp/osc-phase3-9302}
export PATH="$D/bin:$PATH" LAB="$D/lab" KUBECONFIG="$D/kubeconfig"
umask 077
[[ -O "$D" && ! -L "$D" && -f "$KUBECONFIG" ]]
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
case "${1:-status}" in
start)
  exec 9>"$D/runtime.lock"
  if ! flock -n 9; then
    if systemctl --user is-active --quiet oscillator-api; then
      bash scripts/monitor.sh
      bash scripts/monitor-bridge.sh
      echo "Lab already running"
      exit 0
    fi
    # A previous WSL session may still be exiting after Stop-Lab.
    flock -w 90 9 || { echo "Another startup is still in progress"; exit 0; }
  fi
  echo "Starting $(date -u)"
  [[ -d "$LAB/public/lab.git" ]]
  for i in {1..60}; do docker info >/dev/null 2>&1 && break; sleep 2; done
  if [[ "$(docker inspect -f '{{.State.Running}}' k3d-osc-lab-server-0)" != true ]]; then
    k3d cluster start osc-lab --wait --timeout 180s
  fi
  docker start osc-registry osc-moto >/dev/null
  gw=$(docker network inspect k3d-osc-lab --format '{{(index .IPAM.Config 0).Gateway}}')
  systemctl --user is-active --quiet oscillator-source || systemd-run --user --unit=oscillator-source --collect --property=Restart=always --property=RestartSec=5 /usr/bin/python3 "$PWD/scripts/git-bridge.py" "$gw" "$LAB/public"
  for i in {1..90}; do kubectl get nodes --request-timeout=3s >/dev/null 2>&1 && break; sleep 2; done
  bash scripts/registry.sh reconnect
  bash scripts/monitor.sh
  bash scripts/artifacts.sh
  PROFILE=local REPO_URL="http://$gw:19418/lab.git" bash scripts/source.sh
  flux reconcile source git oscillator --timeout=3m
  flux reconcile kustomization oscillator --timeout=3m
  kubectl -n flux-system wait --for=condition=Ready helmrelease/oscillator --timeout=180s
  kubectl -n oscillator rollout status deployment/oscillator --timeout=180s
  kubectl apply -f gitops/loopback.yaml
  node=$(docker inspect k3d-osc-lab-server-0 -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')
  systemctl --user is-active --quiet oscillator-api || systemd-run --user --unit=oscillator-api --collect --property=Restart=always --property=RestartSec=3 /usr/bin/python3 "$PWD/scripts/loopback.py" "$node"
  bash scripts/monitor-bridge.sh
  echo "Spring Lab ready on http://127.0.0.1:18514"
  while systemctl --user is-active --quiet oscillator-api; do sleep 5; done
  ;;
stop)
  systemctl --user stop oscillator-monitor.service oscillator-api.service oscillator-source.service || true
  k3d cluster stop osc-lab
  docker stop osc-registry osc-moto
  flock -w 90 "$D/runtime.lock" true
  ;;
status)
  kubectl -n oscillator get deploy,pods,svc
  kubectl -n spring-monitor get deploy
  kubectl -n spring-canary get deploy,rollout
  kubectl -n flux-system get gitrepositories,kustomizations,helmreleases
  curl -fsS http://127.0.0.1:18514/ready; echo
  ;;
verify)
  python3 scripts/smoke.py http://127.0.0.1:18514 1.2.0
  bash scripts/policy.sh
  python3 monitoring/check.py
  ;;
*) echo 'Use start, status, verify or stop.'; exit 2 ;;
esac
