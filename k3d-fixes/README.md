# k3d filter regression fixes

Two small inputs reproduce the bugs.

- Pass `loadbalancer` followed by `server:0`. The first match used to end the loop, so the server never made it into the result. An invalid second selector also went unchecked.
- Pass `TAG=a\@b` without a node filter. The parser should return the value `TAG=a@b` and an empty filter list. The regression test also checks `TAG=a\@b@server:0;agent:*` to make sure the second `@` still starts the filter.

The two local patches target [k3d revision b4a21b1](https://github.com/k3d-io/k3d/tree/b4a21b12561a79cf7bb2549611ee2b2fea235786). Both include regression tests. Neither has been submitted upstream.

| Case | Change | Local results |
| --- | --- | --- |
| [Selector order](01-order/change.patch) | Deduplicate the load balancer and keep processing later selectors, including invalid ones. | [5 failures before](01-order/before.log) and [7 passes after](01-order/after.log) |
| [Escaped @](02-escape/change.patch) | Accept a single decoded value when all at signs were escaped and no selector was provided. | [3 failures before](02-escape/before.log) and [7 passes after](02-escape/after.log) |

## Reproduce

Use Linux or Ubuntu WSL, Git, Go and the matching upstream source. The original source archive is excluded from this repository. With an existing upstream clone, run these commands from this directory to reconstruct the input.

~~~bash
git -C /path/to/k3d archive --format=tar.gz "$(cat BASE)" > k3d-base.tar.gz
sha256sum -c SHA256SUMS
bash replay.sh
~~~

The replay expects the exact archive digest recorded in [SHA256SUMS](SHA256SUMS). Git and compression versions can affect the archive bytes. If the digest differs, check the source revision and archive generation method before running. You can also use two separate clean checkouts at the pinned revision, apply only tests.diff in each checkout, run the specific regression tests, then apply the corresponding fix.diff and rerun. Each change.patch already contains both files' changes.

The [recorded replay](replay.log) used vendored dependencies, ran the root-module Go tests and checked the two affected packages with go vet. These checks cover parser behavior. They do not exercise a running cluster. See the [upstream license](LICENSE-k3d.txt).
