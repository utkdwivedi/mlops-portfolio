#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${LAB:?set LAB}"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
step=${1:?use initial, upgrade or rollback}
repo="$LAB/repo"
case "$step" in
initial) tag=1.2.0 ;;
upgrade)
  tag=1.2.1
  sed -i 's/tag: "1.2.0"/tag: "1.2.1"/' "$repo/gitops/local/release.yaml"
  git -C "$repo" commit -qam "Deploy oscillator 1.2.1"
  git -C "$repo" push -q ;;
rollback)
  tag=1.2.0
  git -C "$repo" log -1 --format=%s | grep -qx "Deploy oscillator 1.2.1"
  git -C "$repo" revert --no-edit HEAD
  git -C "$repo" push -q ;;
*) exit 2 ;;
esac
rev=$(git -C "$repo" rev-parse HEAD)
echo "$step $tag $rev"
flux reconcile source git oscillator --timeout=3m
flux reconcile kustomization oscillator --timeout=3m
applied=$(kubectl -n flux-system get kustomization oscillator -o jsonpath='{.status.lastAppliedRevision}')
[[ $applied == *"$rev" ]]
flux reconcile helmrelease oscillator --with-source --timeout=4m
kubectl -n oscillator rollout status deploy/oscillator --timeout=120s
kubectl -n oscillator get deploy/oscillator -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -F ":$tag"
echo
digest=$(kubectl -n oscillator get secret oscillator-demo -o jsonpath='{.data.sample}' | base64 -d | sha256sum | cut -d' ' -f1)
test "$digest" = "$(cat "$LAB/expected")"
echo 'Flux decrypted the expected sample'
kubectl -n oscillator port-forward --address=127.0.0.1 svc/oscillator 18460:80 >"$LAB/port.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$pid"
python3 scripts/smoke.py http://127.0.0.1:18460 "$tag"
(cd client && go run . http://127.0.0.1:18460)
kubectl -n oscillator get pods -o custom-columns=NAME:.metadata.name,READY:.status.containerStatuses[0].ready,IMAGE:.status.containerStatuses[0].imageID
