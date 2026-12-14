#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
D=${OSC_HOME:-/var/tmp/osc-phase3-9302}
export PATH="$D/bin:$PATH" KUBECONFIG="$D/kubeconfig"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
python3 monitoring/reliability/install.py
for v in base healthy fault; do
  image=localhost:15050/spring-probe:$v
  docker build -q --build-arg REVISION="$v" -t "$image" monitoring/reliability
  docker push -q "$image"
done
if [[ ${1:-test} != install ]]; then python3 monitoring/reliability/run.py; fi
