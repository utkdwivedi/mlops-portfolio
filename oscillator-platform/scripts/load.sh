#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
D=${OSC_HOME:-/var/tmp/osc-phase3-9302}
export PATH="$D/bin:$PATH" KUBECONFIG="$D/kubeconfig"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
rate=${1:-200}; seconds=${2:-600}; name=${3:-target}
[[ $rate =~ ^[0-9]+$ && $seconds =~ ^[0-9]+$ && "$name" =~ ^[a-zA-Z0-9_-]+$ ]]
((rate>0 && rate<=1000 && seconds>0 && seconds<=900))
out="$D/p4/runs/$name"
mkdir -p "$D/p4/runs"; mkdir "$out"
image=$(python3 -c 'import json;print(json.load(open("monitoring/images.json"))["k6"]["upstream"])')
kubectl -n oscillator get deploy oscillator -o json > "$out/deployment.json"
date -u +%FT%TZ >"$out/start"
code=0
docker run --rm --name "spring-k6-$name" --network k3d-osc-lab --user "$(id -u):$(id -g)" \
  -e K6_NO_USAGE_REPORT=true -e K6_NO_COLOR=true -e RPS="$rate" -e SECONDS_TEST="$seconds" \
  -v "$PWD/monitoring/load.js:/load.js:ro" -v "$out:/results" "$image" run --quiet --no-usage-report \
  --console-output /results/raw.csv --log-format raw /load.js >"$out/k6.log" 2>&1 || code=$?
date -u +%FT%TZ >"$out/end"
echo "$code" >"$out/exit"
[[ -s "$out/summary.json" ]] || { tail -10 "$out/k6.log"; exit 1; }
gzip -f "$out/raw.csv"
python3 - "$out/summary.json" <<'PY'
import sys,json
s=json.load(open(sys.argv[1]))
m=s["metrics"]
print(s["rate"],s["seconds"],m["http_reqs"]["values"],m["http_req_duration"]["values"],m["dropped_iterations"]["values"])
PY
exit "$code"
