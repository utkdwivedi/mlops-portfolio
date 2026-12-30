#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${LAB:?set LAB}"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
mkdir -p "$LAB/stage"
if ! docker inspect osc-moto >/dev/null 2>&1; then
  docker run -d --name osc-moto --network none motoserver/moto:5.1.21@sha256:93ad54da7badce7f9c13e5e6439c93564c764663c42872d2c39f718aa484047a >/dev/null
fi
docker run --rm --network container:osc-moto --entrypoint python -v "$PWD:/src:ro" -w /src \
  -v "$LAB/stage:/stage" motoserver/moto:5.1.21@sha256:93ad54da7badce7f9c13e5e6439c93564c764663c42872d2c39f718aa484047a scripts/model-store.py | tee "$LAB/artifact.json"
sha=$(sha256sum model/spring.onnx | cut -d' ' -f1)
cmp "$LAB/stage/spring.onnx" model/spring.onnx
cm="spring-${sha:0:12}"
kubectl -n oscillator create configmap "$cm" --from-file=spring.onnx="$LAB/stage/spring.onnx" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n oscillator patch configmap "$cm" --type=merge -p '{"immutable":true}'
kubectl -n oscillator annotate configmap "$cm" --overwrite "oscillator.local/s3-version=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["version_id"])' "$LAB/artifact.json")"
