#!/usr/bin/env bash
# For a fresh workstation. This command requires the CLI tools in README.md.
set -euo pipefail
cd "$(dirname "$0")/.."
D=${OSC_HOME:-/var/tmp/osc-phase3-9302}
export LAB="$D/lab" KUBECONFIG="$D/kubeconfig" TRIVY_CACHE_DIR="$D/trivy-cache"
export HELM_CONFIG_HOME="$D/helmconfig" HELM_CACHE_HOME="$D/helmcache" HELM_DATA_HOME="$D/helmdata"
umask 077
if [[ -e "$D/lab" ]] || docker inspect k3d-osc-lab-server-0 >/dev/null 2>&1; then
  echo 'Existing lab detected. Use labctl.sh instead.'; exit 1
fi
mkdir -p "$D/bin"
[[ -O "$D" && ! -L "$D" ]]
for tool in helm flux k3d kubectl go age age-keygen sops trivy docker git python3; do command -v "$tool" >/dev/null; done
for tool in helm flux k3d kubectl age age-keygen sops; do cp "$(command -v "$tool")" "$D/bin/"; done
bash scripts/ci.sh
k3d cluster create osc-lab --api-port 127.0.0.1:16453 --no-lb --image rancher/k3s:v1.37.4-k3s1 \
  --k3s-arg '--disable=traefik,servicelb,metrics-server@server:0' --timeout 300s --kubeconfig-update-default=false --kubeconfig-switch-context=false
k3d kubeconfig get osc-lab > "$KUBECONFIG"
kubectl apply -f gitops/namespace.yaml
flux install --export --version=v2.10.2 --components source-controller,kustomize-controller,helm-controller | kubectl apply -f -
helm repo add kyverno https://kyverno.github.io/kyverno/
helm upgrade --install kyverno kyverno/kyverno -n kyverno --create-namespace --version 3.10.0 \
  --set reportsController.enabled=false --set backgroundController.enabled=false --set cleanupController.enabled=false \
  --set global.legacyPolicyCheck.activeDeadlineSeconds=480 --timeout 12m --wait
bash scripts/policy.sh
bash scripts/registry.sh
python3 scripts/monitor-images.py
bash scripts/monitor.sh
bash scripts/canary.sh install
docker run -d --name osc-moto --network none motoserver/moto:5.1.21@sha256:93ad54da7badce7f9c13e5e6439c93564c764663c42872d2c39f718aa484047a
bash scripts/lab-source.sh prepare
echo 'Lab prepared. Run bash scripts/labctl.sh start.'
