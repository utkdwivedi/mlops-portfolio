"""Replay the complete sweep without adding duplicate MLflow runs."""
import argparse
import csv
from pathlib import Path
import torch
from evaluate import load_model, read, table, R
import spring as s


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--parts",type=int,default=1)
    parser.add_argument("--part",type=int,default=0)
    parser.add_argument("--combine",action="store_true")
    args=parser.parse_args()
    s.require(0<=args.part<args.parts,"partition range")
    grid=list(s.settings())
    if args.combine:
        rows=[]
        for part in range(args.parts):
            with (R/f"replication-{part}.csv").open(encoding="utf-8") as f:
                rows.extend(csv.DictReader(f))
        rows.sort(key=lambda row:row["key"])
        s.require([r["key"] for r in rows]==[r["key"] for r in grid],"incomplete replay")
        s.require(all(float(r["max_weight_diff"])<1e-5 and float(r["validation_diff"])<1e-7 for r in rows),"replay drift")
        table(R/"replication.csv",rows)
        print(f"{len(rows)} replays verified")
        return
    s.setup()
    # Separate workers use separate temporary directories for the regenerated case manifest.
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        s.ROOT=Path(tmp)
        data=s.make_data()
        s.require(s.sha(s.ROOT/"data.json")==s.sha(R/"data.json"),"data drift")
    train,val=data["train"],data["val"]
    del data
    rows=[]
    for cfg in grid[args.part::args.parts]:
        key=cfg["key"]
        record=read(R/"runs"/key/"record.json")
        saved=load_model(key)
        net,curve,scores=s.fit(cfg,train,val)
        delta=max(float((x-y).abs().max()) for x,y in zip(net.state_dict().values(),saved.state_dict().values()))
        diff=abs(scores["val_mse"]-record["scores"]["val_mse"])
        rows.append(dict(key=key,mlflow_id=record["id"],max_weight_diff=delta,validation_diff=diff,
                         same_curve=curve==record["curve"],same_step=scores["chosen_step"]==record["scores"]["chosen_step"]))
        print(key,delta,diff,flush=True)
        s.require(delta<1e-5 and diff<1e-7,"reproduction error")
    table(R/f"replication-{args.part}.csv",rows)


if __name__=="__main__":
    main()
