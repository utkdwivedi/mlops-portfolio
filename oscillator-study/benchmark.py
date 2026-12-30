"""Export the locked PINN and benchmark both CPU runtimes from NumPy input to NumPy output."""
import os
import platform
import time

import numpy as np
import onnx
import onnxruntime as ort
import torch
from evaluate import R, load_model, read, table
import spring as s


def session(path):
    options=ort.SessionOptions()
    options.intra_op_num_threads=1
    options.inter_op_num_threads=1
    options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(path),sess_options=options,providers=["CPUExecutionProvider"])


def export(net,path):
    sample=torch.tensor([[0.,0.2,1.],[1.,0.2,1.]])
    torch.onnx.export(net,sample,str(path),input_names=["t_zeta_omega"],output_names=["x_v"],
                      opset_version=17,dynamo=False,dynamic_axes={"t_zeta_omega":{0:"batch"},"x_v":{0:"batch"}})
    onnx.checker.check_model(str(path),full_check=True)
    return session(path)


def main():
    s.setup()
    key=read(R/"selection.json")["PINN"]["representative"]
    net=load_model(key)
    model_path=R/"spring.onnx"
    engine=export(net,model_path)
    original=s.sha(R/"data.json")
    p=s.make_data()["test"][0]
    s.require(original==s.sha(R/"data.json"),"changed data")
    def eager(arr):
        return net(torch.from_numpy(arr)).numpy()
    def runtime(arr):
        return engine.run(None,{"t_zeta_omega":arr})[0]
    summary=[]
    rng=np.random.default_rng(s.C["seed"])
    with torch.inference_mode():
        max_diff=np.zeros(2)
        for block in p.split(8192):
            a=block.numpy()
            diff=np.abs(eager(a)-runtime(a))
            max_diff=np.maximum(max_diff,diff.max(axis=0))
        s.require(np.all(max_diff<s.C["parity_atol"]),"parity outside tolerance")
        raw=[]
        for n in s.C["benchmark_batches"]:
            a=np.ascontiguousarray(p.numpy()[rng.integers(len(p),size=n)])
            s.require(np.max(np.abs(eager(a)-runtime(a)))<s.C["parity_atol"],"batch mismatch")
            for _ in range(s.C["warmups"]):
                eager(a)
                runtime(a)
            pairs=[("PyTorch",eager),("ONNX Runtime",runtime)]
            samples={name:[] for name,_ in pairs}
            for i in range(s.C["timed_calls"]):
                for name,fn in pairs[::1 if i%2==0 else -1]:
                    start=time.perf_counter_ns()
                    fn(a)
                    elapsed=time.perf_counter_ns()-start
                    samples[name].append(elapsed/1e6)
                    raw.append(dict(batch=n,call=i,engine=name,nanoseconds=elapsed))
            for name,values in samples.items():
                summary.append(dict(engine=name,batch=n,p50_ms=float(np.median(values)),
                                    p95_ms=float(np.quantile(values,.95)),calls=len(values)))
    table(R/"timings.csv",raw)
    result=dict(key=key,onnx_sha256=s.sha(model_path),torch_version=torch.__version__,
                ort_version=ort.__version__,cpu=os.environ.get("PROCESSOR_IDENTIFIER",platform.processor()),
                platform=platform.platform(),python=platform.python_version(),threads=1,
                test_rows=len(p),parity_max_abs_x_v=max_diff.tolist(),timings=summary)
    s.save(R/"benchmark.json",result)
    print(result)


if __name__=="__main__":
    main()
