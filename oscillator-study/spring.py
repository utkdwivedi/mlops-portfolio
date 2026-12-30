"""Unit-displacement damped spring. All synthetic cases are assigned before sampling time."""
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

C = json.loads(Path("config.json").read_text(encoding="utf-8-sig"))
ROOT = Path("results")
ROOT.mkdir(exist_ok=True)


def save(path, record):
    Path(path).write_bytes((json.dumps(record, indent=2, sort_keys=True, allow_nan=False)+"\n").encode())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(test, reason):
    if not test:
        raise ValueError(reason)


def settings():
    for i, (width, feature, seed, weight) in enumerate(itertools.product(
            C["widths"], C["features"], C["seeds"], C["residual_weights"])):
        yield dict(key=f"run{i:03d}", width=width, feature=feature, seed=seed,
                   weight=weight, family="PINN" if weight else "MLP")


def reference(t, z, w):
    # Exact solution in metres and metres per second. Evaluate in float64.
    b = np.sqrt(1.0 - z*z)
    q = w*t
    envelope = np.exp(-z*q)
    return (envelope*(np.cos(b*q)+(z/b)*np.sin(b*q)), -w*envelope*np.sin(b*q)/b)


def make_data():
    gen = np.random.default_rng(C["seed"])
    n = sum(C["cases"].values())
    z = gen.uniform(*C["damping_ratio"], n).astype("<f4")
    w = gen.uniform(*C["natural_rad_s"], n).astype("<f4")
    pairs = np.stack((z,w), axis=1)
    require(0 < z.min() and z.max() < 1 and w.min() > 0, "oscillator regime")
    # Hash the actual float32 parameter pairs consumed by the model.
    keys = pairs.copy().view("<u8").ravel()
    require(np.unique(keys).size == n, "duplicate parameters")
    t = np.linspace(0,C["seconds"],C["times"],dtype="<f4")
    out, start, groups, audit = {}, 0, {}, {}
    lines = ["case_id,split,damping_ratio,natural_rad_s"]
    for split in ("train","val","test"):
        count = C["cases"][split]
        end = start+count
        groups[split] = keys[start:end]
        lines.extend(f"{int(k):016x},{split},{a:.9g},{b:.9g}" for k,(a,b) in zip(groups[split],pairs[start:end]))
        inputs = np.column_stack((np.tile(t,count),np.repeat(pairs[start:end],len(t),axis=0)))
        x,v = reference(*inputs.astype(np.float64).T)
        labels = np.column_stack((x,v)).astype("<f4")
        require(np.isfinite(inputs).all() and np.isfinite(labels).all(), "nonfinite data")
        require(np.array_equal(labels[::len(t)],np.tile([1.,0.],(count,1))),"initial condition")
        out[split] = torch.from_numpy(inputs),torch.from_numpy(labels)
        audit[split] = dict(cases=count,rows=len(inputs),
                            inputs_sha256=hashlib.sha256(inputs).hexdigest(),
                            outputs_sha256=hashlib.sha256(labels).hexdigest())
        start = end
    overlap = {a+"_"+b:len(np.intersect1d(groups[a],groups[b])) for a,b in itertools.combinations(groups,2)}
    require(not any(overlap.values()),"case overlap")
    manifest = ROOT/"cases.csv"
    manifest.write_bytes(("\n".join(lines)+"\n").encode())
    save(ROOT/"data.json",dict(splits=audit,overlap=overlap,manifest=sha(manifest),
         rows=n*len(t),cases=n,finite=True,exact_initial_values=True))
    return out


class Spring(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.interaction = cfg["feature"]=="interaction"
        h = cfg["width"]
        self.net = nn.Sequential(nn.Linear(5 if self.interaction else 4,h),nn.Tanh(),
                                 nn.Linear(h,h),nn.Tanh(),nn.Linear(h,2))

    def state(self, q, z):
        features = [q/6.-1.,(z-.25)*5,torch.cos(q),torch.sin(q)]
        if self.interaction:
            features.append(z*q/2.)
        raw = self.net(torch.cat(features,dim=1))
        scale = 1.-torch.exp(-q)
        return 1.+scale*raw[:,0:1],scale*raw[:,1:2]

    def forward(self, p):
        t,z,w = p.split(1,dim=1)
        x,u = self.state(t*w,z)
        return torch.cat((x,w*u),dim=1)


def objective(net,p,y,weight,offset):
    t,z,w = p.split(1,dim=1)
    x,u = net.state(w*t,z)
    loss = ((x-y[:,:1]).square()+(u-y[:,1:]/w).square()).mean()/2
    if not weight:
        return loss
    # Uniform continuous-time collocation. Only training case parameters are available.
    q = (offset*w*C["seconds"]).requires_grad_(True)
    xc,uc = net.state(q,z)
    dx,du = [torch.autograd.grad(v.sum(),q,create_graph=True)[0] for v in (xc,uc)]
    residual = ((dx-uc).square()+(du+2*z*uc+xc).square()).mean()/2
    return loss+weight*residual


@torch.inference_mode()
def predict(model,p):
    return torch.cat([model(chunk) for chunk in p.split(8192)])


def score(pred,p,y):
    # Equal weight to position and dimensionless velocity.
    scale = torch.stack((torch.ones_like(p[:,2]),p[:,2]),dim=1)
    return float(((pred-y)/scale).square().mean())


def fit(cfg, train, val):
    torch.manual_seed(cfg["seed"])
    rng = torch.Generator().manual_seed(cfg["seed"]+101)
    net = Spring(cfg)
    opt = torch.optim.Adam(net.parameters(),lr=C["lr"])
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt,C["steps"],eta_min=0.00015)
    p,y = train
    vp,vy = (a[:C["validation_probe_cases"]*C["times"]] for a in val)
    curve,best,weights = [],float("inf"),None
    for step in range(1,C["steps"]+1):
        idx = torch.randint(len(p),(C["batch"],),generator=rng)
        off = torch.rand((C["batch"],1),generator=rng)
        loss = objective(net,p[idx],y[idx],cfg["weight"],off)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        scheduler.step()
        if step%C["check_every"]==0 or step==C["steps"]:
            mse = score(predict(net,vp),vp,vy)
            curve.append(dict(step=step,probe_mse=mse,batch_objective=float(loss.detach())))
            if mse < best:
                chosen,best = step,mse
                weights = {k:v.detach().clone() for k,v in net.state_dict().items()}
    require(weights is not None,"invalid loss")
    net.load_state_dict(weights)
    val_mse = score(predict(net,val[0]),*val)
    return net.eval(),curve,dict(chosen_step=chosen,val_mse=val_mse)


def setup():
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
