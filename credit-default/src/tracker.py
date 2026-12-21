"""Only a local directory is used as a tracking backend."""
import os
os.environ.update(MLFLOW_ALLOW_FILE_STORE="true", MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR="false",
                  MLFLOW_DISABLE_TELEMETRY="true", DO_NOT_TRACK="1")
from contextlib import contextmanager
from core import ROOT, CFG, write, digest
import mlflow


@contextmanager
def run(name, params):
    uri = (ROOT / ".tracking").as_uri()
    mlflow.set_tracking_uri(uri)
    exp = mlflow.set_experiment("UCI 350 local study")
    if not exp.artifact_location.startswith(uri):
        raise ValueError("Experiment must be local")
    with mlflow.start_run(experiment_id=exp.experiment_id, run_name=name) as active:
        mlflow.log_params(dict(seed=CFG["seed"], version=CFG["version"],
                               snapshot=CFG["source_sha256"], **params))
        mlflow.log_artifact(str(ROOT / "protocol.json"))
        yield active.info.run_id


def log(values, paths=(), step=None):
    mlflow.log_metrics(values, step=step)
    for path in paths:
        mlflow.log_artifact(str(path))


def export(run_ids, path):
    mlflow.set_tracking_uri((ROOT / ".tracking").as_uri())
    client = mlflow.tracking.MlflowClient()
    exports = []
    for rid in run_ids:
        result = client.get_run(rid)
        items = client.list_artifacts(rid)
        if result.info.status != "FINISHED" or not items:
            raise ValueError("Incomplete experiment")
        hashes = {a.path: digest(client.download_artifacts(rid, a.path)) for a in items}
        exports.append(dict(id=rid, name=result.info.run_name, status=result.info.status,
                            parameters=result.data.params, metrics=result.data.metrics,
                            artifacts=hashes))
    write(path, exports)
