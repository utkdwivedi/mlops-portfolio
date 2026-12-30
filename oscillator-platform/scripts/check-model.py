import json
import sys
from hashlib import sha256
from pathlib import Path
root=Path(__file__).resolve().parents[1] / "model"
model=Path(sys.argv[1]) if len(sys.argv)>1 else root/"spring.onnx"
manifest=json.loads((root/"manifest.json").read_text())
if sha256(model.read_bytes()).hexdigest()!=manifest["sha256"]:
    raise SystemExit("Blocked release: model SHA-256 mismatch")
print("Verified ONNX for MLflow run",manifest["mlflow_run"])
