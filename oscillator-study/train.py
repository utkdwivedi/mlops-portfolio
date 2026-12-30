"""Local experiment tracking and resumable validation sweep."""
import argparse
import json
import os
import time
from pathlib import Path
os.environ["MLFLOW_ALLOW_FILE_STORE"]="true"
os.environ["MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR"]="false"
import mlflow
import torch
import spring as s

R=s.ROOT


def tracker():
    mlflow.set_tracking_uri((R/"mlruns").resolve().as_uri())
    return mlflow.set_experiment("Damped spring residual study").experiment_id


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--only", help="Train a single run key in a fresh directory")
    args=parser.parse_args()
    s.setup()
    exp=tracker()
    grid=list(s.settings())
    if args.only:
        grid=[g for g in grid if g["key"]==args.only]
        s.require(grid,"unknown key")
    data=s.make_data()
    train,val=data["train"],data["val"]
    del data
    common=dict(config_sha=s.sha("config.json"),source_sha=s.sha("spring.py"),
                trainer_sha=s.sha("train.py"),data_sha=s.sha(R/"data.json"))
    (R/"runs").mkdir(exist_ok=True)
    for cfg in grid:
        key=cfg["key"]
        target=R/"runs"/key
        target.mkdir(exist_ok=True)
        rec=target/"record.json"
        ckpt=target/"model.pt"
        if rec.exists():
            saved=json.loads(rec.read_text())
            s.require(saved["inputs"]==common and saved["settings"]==cfg and
                      s.sha(ckpt)==saved["model_sha"] and
                      mlflow.get_run(saved["id"]).info.status=="FINISHED","incomplete resume")
            continue
        start=time.perf_counter()
        with mlflow.start_run(experiment_id=exp,run_name=key) as active:
            mlflow.log_params({**cfg,**common,"steps":s.C["steps"],"lr":s.C["lr"],"batch":s.C["batch"]})
            net,curve,scores=s.fit(cfg,train,val)
            torch.save(net.state_dict(),ckpt)
            for point in curve:
                mlflow.log_metrics({k:v for k,v in point.items() if k!="step"},step=point["step"])
            scores["train_and_log_seconds"]=time.perf_counter()-start
            mlflow.log_metrics(scores)
            record=dict(id=active.info.run_id,settings=cfg,inputs=common,model_sha=s.sha(ckpt),
                        scores=scores,curve=curve)
            s.save(target/"trial.json",record)
            for f in (target/"trial.json",ckpt,Path("config.json")):
                mlflow.log_artifact(str(f))
        (target/"trial.json").replace(rec)
        print(key,record["id"],scores,flush=True)


if __name__=="__main__":
    run()
