"""Rebuild the development experiment without touching the held-out scores or original files."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="credit-replay-") as tmp:
        copy = Path(tmp)
        for name in ["data", "src"]:
            shutil.copytree(root / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ["protocol.json", "requirements.lock"]:
            shutil.copy2(root / name, copy / name)
        subprocess.run([sys.executable, "src/train.py"], cwd=copy, check=True)
        for name in ["results/partitions.csv", "results/development_scores.csv", "results/folds.csv"]:
            if (copy / name).read_bytes() != (root / name).read_bytes():
                raise RuntimeError(f"Replay differed in {name}")
        def freeze(folder):
            return json.loads((folder / "model/freeze.json").read_text())
        for field in ["winner", "cutoff", "test_id_hash", "audit", "max_reload_diff"]:
            if freeze(root)[field] != freeze(copy)[field]:
                raise RuntimeError(f"Frozen record differed in {field}")
        print("Replay matched partitions, all development predictions, fold audits, winner and cutoff.")
        print("The replay did not evaluate the holdout.")


if __name__ == "__main__":
    main()
