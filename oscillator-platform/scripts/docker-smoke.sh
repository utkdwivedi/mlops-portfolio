#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
image=${1:-oscillator:1.2.0}
docker build --target test -t oscillator:tests .
docker run --rm --read-only --tmpfs /tmp oscillator:tests
docker build -t "$image" .
id=$(docker run -d --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges -p 127.0.0.1::8000 "$image")
trap 'docker rm -f "$id" >/dev/null' EXIT
port=$(docker port "$id" 8000/tcp | head -1)
test "$(docker exec "$id" id -u)" = 10001
python3 scripts/smoke.py "http://$port" local
docker image inspect "$image" --format '{{.Id}}'
