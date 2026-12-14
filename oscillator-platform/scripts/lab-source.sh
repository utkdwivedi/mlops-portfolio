#!/usr/bin/env bash
# Create a read-only, temporary repository holding only the chart and lab manifests.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${LAB:?set LAB to a new temporary directory}"
[[ "$(kubectl config current-context)" == k3d-osc-lab ]]
umask 077
mkdir -p "$LAB/public" "$LAB/repo/gitops"
test ! -e "$LAB/identity"
age-keygen -o "$LAB/identity" 2>/dev/null
age-keygen -o "$LAB/unrelated" 2>/dev/null
cp -R charts "$LAB/repo/"
cp -R gitops/local "$LAB/repo/gitops/"
echo '  - secret.enc.yaml' >> "$LAB/repo/gitops/local/kustomization.yaml"
value=$(python3 -c 'import secrets;print(secrets.token_hex(16))')
manifest="$LAB/repo/gitops/local/secret.enc.yaml"
kubectl -n oscillator create secret generic oscillator-demo --from-literal=sample="$value" --dry-run=client -o yaml |
  sops encrypt --age "$(age-keygen -y "$LAB/identity")" --encrypted-regex '^(data|stringData)$' --input-type yaml --output-type yaml /dev/stdin >"$manifest"
if SOPS_AGE_KEY_FILE="$LAB/unrelated" sops decrypt "$manifest" >/dev/null 2>&1; then
  echo 'Wrong identity was accepted' >&2; exit 1
fi
printf %s "$value" | sha256sum | cut -d' ' -f1 >"$LAB/expected"
echo "Unrelated age identity denied"
kubectl -n flux-system create secret generic oscillator-age --from-file=age.agekey="$LAB/identity" --dry-run=client -o yaml | kubectl apply -f -
git init -q -b main "$LAB/repo"
git -C "$LAB/repo" config user.name 'Local lab'
git -C "$LAB/repo" config user.email 'lab@localhost.invalid'
git -C "$LAB/repo" add charts gitops
git -C "$LAB/repo" commit -qm 'Deploy oscillator 1.2.0 with encrypted demo'
git init -q --bare -b main "$LAB/public/lab.git"
git -C "$LAB/repo" remote add origin "$LAB/public/lab.git"
git -C "$LAB/repo" push -qu origin main
if [[ ${1:-serve} == prepare ]]; then exit 0; fi
gw=$(docker network inspect k3d-osc-lab --format '{{(index .IPAM.Config 0).Gateway}}')
python3 scripts/git-bridge.py "$gw" "$LAB/public" >"$LAB/git.log" 2>&1 &
echo "$!" >"$LAB/git.pid"
sleep 1
export REPO_URL="http://$gw:19418/lab.git" PROFILE=local
git ls-remote "$REPO_URL" refs/heads/main
bash scripts/source.sh
wait "$(cat "$LAB/git.pid")"
