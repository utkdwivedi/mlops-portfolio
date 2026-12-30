"""Audit completed study, re-train the selected examples and independently check exported inference."""
import numpy as np
import torch
import spring as s
import benchmark as b
from evaluate import R, read, load_model, verify_records
from relocate import relocate


def main():
    s.setup()
    relocate()
    rows=verify_records()
    selected=read(R/"selection.json")
    s.require(s.sha(R/"runs.csv")==selected["runs_sha256"],"run inventory")
    original=s.sha(R/"data.json")
    data=s.make_data()
    s.require(original==s.sha(R/"data.json"),"manifest drift")
    summary={"completed_runs":len(rows),"pinned_inputs":True}
    for family in ("MLP","PINN"):
        k=selected[family]["representative"]
        record=read(R/"runs"/k/"record.json")
        net,curve,scores=s.fit(record["settings"],data["train"],data["val"])
        saved=load_model(k)
        delta=max(float((x-y).abs().max()) for x,y in zip(net.state_dict().values(),saved.state_dict().values()))
        s.require(abs(scores["val_mse"]-record["scores"]["val_mse"])<1e-7 and delta<1e-5,"replay failed")
        summary[family]=dict(run=k,validation=scores["val_mse"],max_weight_difference=delta,
                             curve_identical=curve==record["curve"])
    raw=read(R/"benchmark.json")
    s.require(raw["onnx_sha256"]==s.sha(R/"spring.onnx"),"ONNX digest")
    engine=b.session(R/"spring.onnx")
    test_x=data["test"][0]
    worst=np.zeros(2)
    with torch.inference_mode():
        for p in test_x.split(4096):
            pred=engine.run(None,{"t_zeta_omega":p.numpy()})[0]
            worst=np.maximum(worst,np.abs(pred-saved(p).numpy()).max(0))
    s.require(np.max(worst)<s.C["parity_atol"],"parity")
    summary["onnx_max_abs_diff"]=worst.tolist()
    summary["onnx_rows"]=len(test_x)
    s.save(R/"replay.json",summary)
    print(summary)


if __name__=="__main__":
    main()
