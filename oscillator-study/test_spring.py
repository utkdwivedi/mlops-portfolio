import csv
import itertools
import unittest
import numpy as np
from scipy.integrate import solve_ivp
import torch
import spring as s


class SpringTests(unittest.TestCase):
    def test_exact_solution(self):
        t=np.linspace(0,6,100)
        for z,w in itertools.product([.05,.25,.45],[.8,1.3,1.8]):
            numerical=solve_ivp(lambda _,y:[y[1],-2*z*w*y[1]-w**2*y[0]],(0,6),[1.,0.],
                                t_eval=t,rtol=1e-11,atol=1e-13)
            np.testing.assert_allclose(s.reference(t,z,w),numerical.y,rtol=0,atol=1.e-9)

    def test_exact_ode(self):
        class Exact:
            def state(self,q,z):
                b=torch.sqrt(1-z*z)
                return (torch.exp(-z*q)*(torch.cos(b*q)+z*torch.sin(b*q)/b),
                        -torch.exp(-z*q)*torch.sin(b*q)/b)
        p=torch.tensor([[1.,.1,1.6],[4.1,.4,1.2]],dtype=torch.float64)
        labels=torch.from_numpy(np.column_stack(s.reference(*p.numpy().T)))
        self.assertLess(float(s.objective(Exact(),p,labels,1.,torch.tensor([[.5],[.8]])).detach()),1.e-20)

    def test_manifest(self):
        with open(s.ROOT/"cases.csv",encoding="utf8") as f:
            groups={p:set() for p in s.C["cases"]}
            seen=set()
            for row in csv.DictReader(f):
                pair=np.array([row["damping_ratio"],row["natural_rad_s"]],dtype="<f4")
                ident=f"{int(pair.view('<u8')[0]):016x}"
                self.assertEqual(row["case_id"],ident)
                self.assertNotIn(ident,seen)
                seen.add(ident)
                groups[row["split"]].add(ident)
            self.assertEqual({p:len(g) for p,g in groups.items()},s.C["cases"])

    def test_physics_term_changes_gradients(self):
        p=torch.tensor([[.2,.1,1.],[1.,.3,1.5]])
        off=torch.tensor([[.3],[.7]])
        labels=torch.ones(2,2)
        for feature in s.C["features"]:
            model=s.Spring(dict(width=24,feature=feature))
            vals=[]
            for w in [0.,1.]:
                model.zero_grad()
                s.objective(model,p,labels,w,off).backward()
                vals.append(torch.cat([a.grad.flatten() for a in model.parameters()]))
            self.assertFalse(torch.allclose(*vals))
            self.assertTrue(all(torch.isfinite(a).all() for a in vals))

    def test_initial_values(self):
        for feature in s.C["features"]:
            p=torch.tensor([[0.,.1,1.],[0.,.4,1.5]])
            self.assertTrue(torch.equal(s.Spring(dict(width=24,feature=feature))(p),torch.tensor([[1.,0.],[1.,0.]])))


if __name__=="__main__":
    unittest.main()
