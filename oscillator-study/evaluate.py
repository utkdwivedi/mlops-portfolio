"""Verify the MLflow records, lock selection from validation, then evaluate the locked set."""
from collections import defaultdict
import csv
import json
import statistics as stats
import sys

import numpy as np
import torch
import spring as s

R=s.ROOT


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def table(path,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_model(k):
    directory=R/"runs"/k
    info=read(directory/"record.json")
    s.require(info["model_sha"]==s.sha(directory/"model.pt"),"modified checkpoint")
    model=s.Spring(info["settings"])
    model.load_state_dict(torch.load(directory/"model.pt",map_location="cpu",weights_only=True))
    return model.eval()


def verify_records():
    from train import tracker,mlflow
    exp=tracker()
    client=mlflow.tracking.MlflowClient()
    runs=client.search_runs([exp],"attributes.status = 'FINISHED'",max_results=1000)
    by_id={r.info.run_id:r for r in runs}
    grid=list(s.settings())
    s.require(len(runs)==len(grid),"wrong number of completed runs")
    seen=set()
    rows=[]
    for cfg in grid:
        d=R/"runs"/cfg["key"]
        row=read(d/"record.json")
        run=by_id[row["id"]]
        s.require(run.info.experiment_id==exp and row["id"] not in seen,"duplicate run")
        seen.add(row["id"])
        s.require(cfg==row["settings"],"grid mismatch")
        for key,path in [("source_sha","spring.py"),("trainer_sha","train.py"),
                         ("config_sha","config.json"),("data_sha",R/"data.json")]:
            s.require(row["inputs"][key]==s.sha(path)==run.data.params[key],key)
        for name,value in cfg.items():
            s.require(run.data.params[name]==str(value),"MLflow parameter mismatch")
        for name,value in row["scores"].items():
            s.require(run.data.metrics[name]==value,"MLflow metric mismatch")
        history=client.get_metric_history(row["id"],"probe_mse")
        s.require(sorted((m.step,m.value) for m in history)==
                  [(pt["step"],pt["probe_mse"]) for pt in row["curve"]],"curve mismatch")
        artifacts=R/"mlruns"/exp/row["id"]/"artifacts"
        s.require(s.sha(artifacts/"model.pt")==row["model_sha"]==s.sha(d/"model.pt"),"artifact mismatch")
        s.require(s.sha(artifacts/"config.json")==s.sha("config.json") and
                  s.sha(artifacts/"trial.json")==s.sha(d/"record.json"),"trial mismatch")
        rows.append({**cfg,**row["scores"],"run_id":row["id"],"model_sha":row["model_sha"]})
    table(R/"runs.csv",rows)
    return rows


def select():
    rows=verify_records()
    groups=defaultdict(list)
    for row in rows:
        groups[(row["width"],row["feature"],row["weight"])].append(row)
    ranking=[]
    for (h,f,w),group in groups.items():
        mses=[r["val_mse"] for r in group]
        s.require(sorted(r["seed"] for r in group)==sorted(s.C["seeds"]),"incomplete group")
        ranking.append(dict(width=h,feature=f,weight=w,family=group[0]["family"],
                            val_mean=stats.mean(mses),val_sd=stats.stdev(mses)))
    ranking.sort(key=lambda g:g["val_mean"])
    table(R/"validation.csv",ranking)
    winners={}
    for family in ["MLP","PINN"]:
        best=next(g for g in ranking if g["family"]==family)
        ordered=sorted(groups[(best["width"],best["feature"],best["weight"])],key=lambda r:r["val_mse"])
        # For an even count use the lower of the two central validation errors.
        winners[family]=dict(group=best,keys=[r["key"] for r in ordered],
                             representative=ordered[(len(ordered)-1)//2]["key"])
    best=winners["PINN"]["group"]
    winners["matched_control"]=[r["key"] for r in groups[(best["width"],best["feature"],0.)]]
    winners["runs_sha256"]=s.sha(R/"runs.csv")
    lock=R/"selection.json"
    if lock.exists():
        s.require(read(lock)==winners,"selection changed")
    else:
        s.save(lock,winners)
    print(winners)


def metrics(pred,target):
    errors=(pred-target).astype(np.float64)
    obs=target.astype(np.float64)
    out={}
    for k,col in enumerate(["x","v"]):
        y=obs[:,k]
        e=errors[:,k]
        out[col+"_r2"]=float(1.-np.dot(e,e)/np.sum((y-y.mean())**2))
        out[col+"_mae"]=float(np.abs(e).mean())
        out[col+"_rmse"]=float(np.sqrt(np.mean(e**2)))
        out[col+"_case_mae_p95"]=float(np.quantile(np.abs(e).reshape(-1,s.C["times"]).mean(1),.95))
    return out


def evaluate():
    sel=read(R/"selection.json")
    s.require(s.sha(R/"runs.csv")==sel["runs_sha256"],"different run table")
    original=s.sha(R/"data.json")
    p,y=s.make_data()["test"]
    s.require(s.sha(R/"data.json")==original,"data changed")
    rows=[]
    for key in sorted(set(sel["MLP"]["keys"]+sel["PINN"]["keys"]+sel["matched_control"])):
        info=read(R/"runs"/key/"record.json")
        s.require(info["inputs"]["data_sha"]==original,"data mismatch")
        pred=s.predict(load_model(key),p)
        row={**info["settings"],"run_id":info["id"],"test_mse":s.score(pred,p,y),
             **metrics(pred.numpy(),y.numpy())}
        s.require(all(np.isfinite(v) for v in row.values() if isinstance(v,float)),"nonfinite result")
        rows.append(row)
    table(R/"heldout.csv",rows)
    report={}
    for family in ["MLP","PINN","matched_control"]:
        keys=sel[family] if family=="matched_control" else sel[family]["keys"]
        selected=[r for r in rows if r["key"] in keys]
        summary={}
        for metric in list(rows[0])[list(rows[0]).index("test_mse"):]:
            sample=[r[metric] for r in selected]
            summary[metric]=dict(mean=stats.mean(sample),sd=stats.stdev(sample))
        report[family]=summary
    s.save(R/"metrics.json",report)
    print(report)


if __name__=="__main__":
    s.setup()
    {"select":select,"test":evaluate}[sys.argv[1]]()
