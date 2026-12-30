#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/check-model.py
python3 -m unittest discover -s monitoring/tests -v
(cd client && go test -v ./...)
helm lint charts/oscillator
helm template oscillator charts/oscillator >/dev/null
helm template oscillator charts/oscillator --set image.pullSecret=oscillator-pull --set modelConfigMap=spring-f336c229d886 >/dev/null
bash scripts/docker-smoke.sh oscillator:1.2.0
printf '%s\n' 'FROM oscillator:1.2.0' 'LABEL org.opencontainers.image.version=1.2.1' 'ENV OSC_REVISION=1.2.1' | docker build -t oscillator:1.2.1 -
for tag in 1.2.0 1.2.1; do
  trivy image --scanners vuln --ignore-unfixed --severity HIGH,CRITICAL --exit-code 1 --timeout 10m "oscillator:$tag"
done
