#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
node=$(docker inspect k3d-osc-lab-server-0 -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')
systemctl --user is-active --quiet oscillator-monitor || systemd-run --user --unit=oscillator-monitor --collect --property=Restart=always --property=RestartSec=3 /usr/bin/python3 "$PWD/scripts/loopback.py" "$node" monitor
