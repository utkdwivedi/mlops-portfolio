#!/usr/bin/env bash
# Rebuild both independent candidate changes from the bundled upstream snapshot.
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
if ! command -v go >/dev/null && [[ -x /var/tmp/osc-phase3-9302/bin/go ]]; then
    export PATH="/var/tmp/osc-phase3-9302/bin:$PATH"
fi
export GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off GOTELEMETRY=off
export GOFLAGS="-p=4 -mod=vendor"
go version
sha256sum -c SHA256SUMS
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
for candidate in 01-order 02-escape; do
    echo "Testing $candidate"
    if [[ $candidate == 01-order ]]; then
        pkg=pkg/util
        test=TestFilterNodesLoadBalancer
        expected=5
    else
        pkg=cmd/util
        test=TestSplitFiltersFromFlagEscapedAt
        expected=3
    fi
    dest=$sandbox/$candidate
    mkdir "$dest"
    tar xzf "$root/k3d-base.tar.gz" -C "$dest"
    (
        cd "$dest"
        git init -q
        git apply --check "$root/$candidate/change.patch"
        git apply "$root/$candidate/tests.diff"
        if go test -count=1 -run "^$test$" -v "./$pkg" >"$dest/baseline.log" 2>&1; then
            echo "Expected regression was absent"; exit 1
        fi
        grep -F -- "--- FAIL: $test/" baseline.log
        [[ $(grep -cF -- "--- FAIL: $test/" baseline.log) == "$expected" ]]
        git apply "$root/$candidate/fix.diff"
        git apply --reverse --check "$root/$candidate/change.patch"
        [[ -z $(gofmt -l "$pkg/filter.go" "$pkg/filter_test.go") ]]
        go test -count=1 -run "^$test$" -v "./$pkg"
        go test -count=1 ./...
        go vet "./$pkg"
    )
done
echo "Both patch replays passed."
