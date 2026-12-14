#!/usr/bin/env bash
set -euo pipefail
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
if ! docker inspect osc-registry >/dev/null 2>&1; then
  docker run -d --name osc-registry --network k3d-osc-lab -p 127.0.0.1:15050:5000 registry:3@sha256:b16f50434f3fc0f545c4b340b166b0d80f229c027859729bff1407396d006586
fi
reg=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' osc-registry)
[[ "$reg" =~ ^[0-9.]+$ ]]
docker exec k3d-osc-lab-server-0 sh -c "mkdir -p /var/lib/rancher/k3s/agent/etc/containerd/certs.d/localhost:15050; echo 'server = \"http://$reg:5000\"' > /var/lib/rancher/k3s/agent/etc/containerd/certs.d/localhost:15050/hosts.toml"
if [[ ${1:-publish} == reconnect ]]; then exit 0; fi
for tag in 1.2.0 1.2.1; do
  docker tag oscillator:$tag localhost:15050/oscillator:$tag
  docker push localhost:15050/oscillator:$tag
done
