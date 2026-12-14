"""Update the optional AWS release file after a successful push to ECR."""
from pathlib import Path
import re
import sys

repo,commit,digest=sys.argv[1:]
if not (re.fullmatch(r"[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/[a-z0-9/_-]+",repo)
        and re.fullmatch(r"[0-9a-f]{40}",commit)
        and re.fullmatch("sha256:[0-9a-f]{64}",digest)):
    raise ValueError("Expected ECR URL, commit and OCI digest")
p=Path("gitops/aws/release.yaml")
source=Path("gitops/local/release.yaml").read_text().split("    image:\n")[0]
p.write_text(source+f'    image:\n      repository: {repo}\n      tag: "{commit}"\n      digest: "{digest}"\n      pullSecret: oscillator-pull\n')
