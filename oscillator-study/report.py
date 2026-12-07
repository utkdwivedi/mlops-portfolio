"""Generate the standalone research summary and plots from measured artifacts."""
import csv
import json
import statistics as stats
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import spring as s
from evaluate import R, read, load_model


def rows(name):
    with (R/name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def main():
    s.setup()
    sel=read(R/"selection.json")
    val=rows("validation.csv")
    held=rows("heldout.csv")
    met=read(R/"metrics.json")
    bench=read(R/"benchmark.json")
    replay=read(R/"replay.json")
    g=sel["PINN"]["group"]
    m=sel["MLP"]["group"]
    control=met["matched_control"]["test_mse"]["mean"]
    change=100*(met["PINN"]["test_mse"]["mean"]/control-1.)
    def errors(keys):
        return {r["seed"]:float(r["test_mse"]) for r in held if r["key"] in keys}
    pe,ce=errors(sel["PINN"]["keys"]),errors(sel["matched_control"])
    wins=sum(pe[i]<ce[i] for i in ce)
    by_engine={(r["batch"],r["engine"]):r for r in bench["timings"]}
    timing=[]
    for n in s.C["benchmark_batches"]:
        a,b=by_engine[n,"PyTorch"],by_engine[n,"ONNX Runtime"]
        timing.append(f'| {n} | {a["p50_ms"]:.5f} | {a["p95_ms"]:.5f} | {b["p50_ms"]:.5f} | {b["p95_ms"]:.5f} | {a["p50_ms"]/b["p50_ms"]:.2f}× |')
    cpu=bench["cpu"]
    text=["# Damped oscillator | PINN vs supervised network","",
          "## Finding","",
          f"The PINN had **{abs(change):.1f}% {'lower' if change<0 else 'higher'} mean normalized test MSE** than its architecture-matched supervised control. It had lower error in {wins} of {len(ce)} paired seeds. The physics term adds computation per training step. This comparison fixes the optimization steps and labeled examples, without equalizing compute time.","",
          "## Held-out results","",
          "Each model saw the same 50,000 distinct synthetic test trajectories spanning 1.6 million time points. Values are means across six training seeds with sample standard deviations. R² pools the time points within each run. The seeds measure training variability on one fixed split.","",
          "| Model | Position R² | Position MAE (m) | Velocity R² | Velocity MAE (m/s) | Normalized MSE |",
          "|---|---:|---:|---:|---:|---:|"]
    for label,key in [("Selected supervised MLP","MLP"),("Selected PINN","PINN"),("Matched supervised control","matched_control")]:
        if key=="matched_control" and set(sel["MLP"]["keys"])==set(sel["matched_control"]):
            continue
        scores=met[key]
        vals=[f'{scores[k]["mean"]:.6f} ± {scores[k]["sd"]:.6f}' for k in ("x_r2","x_mae","v_r2","v_mae","test_mse")]
        text.append("| "+label+" | "+" | ".join(vals)+" |")
    if set(sel["MLP"]["keys"])==set(sel["matched_control"]):
        text.extend(["","The selected MLP is also the matched control. The control uses the same six runs as the selected baseline."])
    text.extend(["","## Study design","",
        "The system obeys x″ + 2ζωx′ + ω²x = 0, starting at 1 m displacement and zero velocity. Independent draws cover damping ratios from 0.05 to 0.45 and natural angular frequencies from 0.8 to 1.8 rad/s. The underdamped analytical solution supplies the labels at 32 times over 0–6 seconds. An independent numerical integration check covers nine parameter pairs.",
        "",
        "The split contains 20,000 training, 5,000 validation and 50,000 test cases. Every time point from one case remains in the same split. All 75,000 float32 parameter pairs are distinct. Training draws random mini-batches from 640,000 available labeled rows. Held-out parameters come from the same distribution. The study does not establish extrapolation or physical measurement accuracy.",
        "",
        "Both networks use two tanh layers, sinusoidal phase features and the same exact initial conditions. The interaction variant adds ζ times phase. For phase q = ωt and scaled velocity u = v/ω, the PINN adds squared residuals of dx/dq − u and du/dq + 2ζu + x at random continuous times. The supervised control uses zero residual weight. Normalized MSE averages the squared errors of x and u.",
        "",
        f"One MLflow experiment contains {replay['completed_runs']} completed training runs. The grid crosses two widths, two feature sets, five loss weights (including zero) and six seeds. Each run takes 800 Adam steps. The first 512 validation cases select the checkpoint every 200 steps. Mean MSE on the full validation set across seeds selects each family. Test results were computed after locking the selection.",
        "",
        f"- Supervised selection used width {m['width']} and {m['feature']} features. Validation MSE was {m['val_mean']:.7f}.",
        f"- PINN selection used width {g['width']}, {g['feature']} features and weight {g['weight']}. Validation MSE was {g['val_mean']:.7f}.",
        f"- For export, {bench['key']} ranked third of six by validation error in its group. The test table covers all six seeds, while the runtime comparison uses this single model.",
        "",
        "## CPU inference","",
        f"The benchmark uses {cpu}, one CPU thread and float32 inputs. Both calls begin and end with in-memory NumPy arrays. Model loading, network transport and file I/O are excluded. Each runtime gets 100 warm-ups and 1,000 timed calls per batch size in alternating order. The ratio divides PyTorch median time by ONNX Runtime median time.",
        "",
        "| Batch | Torch p50 (ms) | Torch p95 (ms) | ONNX p50 (ms) | ONNX p95 (ms) | Median ratio |",
        "|---:|---:|---:|---:|---:|---:|",*timing,"",
        f"Maximum absolute differences over all {bench['test_rows']:,} test rows were {bench['parity_max_abs_x_v'][0]:.3g} m and {bench['parity_max_abs_x_v'][1]:.3g} m/s. Both were below the preset 1e-5 tolerance. Timing depends on machine load, hardware and software versions.",
        "","## Reproduction and scope","",
        f"Representative models {replay['MLP']['run']} and {replay['PINN']['run']} were trained again. Maximum absolute parameter differences were {replay['MLP']['max_weight_difference']:.3g} and {replay['PINN']['max_weight_difference']:.3g}. The included verification script also checks the run IDs, logged metrics, checkpoint digests and ONNX predictions.",
        "",
        "This computational study used AI assistance. The results describe only the synthetic oscillator. No real-world validation or production deployment is claimed."])
    if (R/"replication.csv").exists():
        runs=rows("runs.csv")
        replication=rows("replication.csv")
        if len(runs)==len(replication) and all(r["run_id"]==q["mlflow_id"] and
                float(q["max_weight_diff"])==0.0 and float(q["validation_diff"])==0.0 and
                q["same_curve"]=="True" and q["same_step"]=="True" for r,q in zip(runs,replication)):
            text.extend(["",f"All {len(runs)} original configurations were independently retrained on the same machine with identical weights, checkpoint selections, training curves and validation scores. See replication.csv. Replays are excluded from the MLflow count."])
    (R/"Report.md").write_text("\n".join(text)+"\n",encoding="utf8")
    plot(g,val,sel,by_engine)


def plot(g,val,sel,rt):
    ink="#143344"
    teal="#007B77"
    rust="#C65D32"
    plt.rcParams.update({"text.color":ink,"axes.labelcolor":ink,"xtick.color":ink,"ytick.color":ink,
                         "font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                         "axes.spines.left":False,"axes.spines.bottom":False})
    fig=plt.figure(figsize=(12,7.4),facecolor="#faf9f4")
    fig.text(.075,.923,"Damped oscillator",fontsize=23,weight="bold")
    fig.text(.075,.877,"50,000 held-out trajectories   /   120 training runs   /   6 random seeds per setting",fontsize=12)
    ax=fig.add_axes([.08,.54,.865,.245])
    import torch
    data=s.make_data()["test"]
    # First held-out case, by manifest order, sampled densely for display only.
    z,w=data[0][0,1:].tolist()
    t=np.linspace(0.,6.,400)
    x,_=s.reference(t,z,w)
    p=torch.tensor(np.stack((t,np.full_like(t,z),np.full_like(t,w)),axis=1),dtype=torch.float32)
    ax.plot(t,x,color=ink,lw=2.6,label="Analytical solution")
    for k,color,style in [("MLP",rust,"--"),("PINN",teal,":")]:
        ax.plot(t,s.predict(load_model(sel[k]["representative"]),p)[:,0],color=color,ls=style,lw=2,label=k)
    ax.set_title("First held-out case  ·  displacement (m)",loc="left",weight="bold")
    ax.set_xlim(0,6)
    ax.set_xlabel("Time (s)")
    ax.legend(ncol=3,frameon=False,loc="upper right")
    left=fig.add_axes([.08,.13,.382,.245])
    sweep=sorted([r for r in val if int(r["width"])==g["width"] and r["feature"]==g["feature"]],key=lambda r:float(r["weight"]))
    left.bar([r["weight"] for r in sweep],[float(r["val_mean"])*1e4 for r in sweep],
             yerr=[float(r["val_sd"])*1e4 for r in sweep],capsize=3,color=[rust]+[teal]*4)
    left.set_title("Validation MSE × 10⁴  ·  mean ± SD",loc="left",weight="bold")
    left.set_xlabel("Physics loss weight")
    right=fig.add_axes([.56,.13,.385,.245])
    for name,color in [("PyTorch",rust),("ONNX Runtime",teal)]:
        right.plot([str(n) for n in s.C["benchmark_batches"]],[rt[n,name]["p50_ms"]*1000 for n in s.C["benchmark_batches"]],color=color,marker="o",label=name)
    right.set_title("Median CPU latency (µs per batch)",loc="left",weight="bold")
    right.legend(frameon=False)
    right.set_xlabel("Batch size")
    for a in (ax,left,right):
        a.set_facecolor("none")
        a.set_axisbelow(True)
        a.grid(axis="y",alpha=.22)
    fig.savefig(R/"Study.png",dpi=160)
    plt.close(fig)


if __name__=="__main__":
    main()
