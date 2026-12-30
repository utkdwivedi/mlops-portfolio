"""Offline tests for alert deduplication, revision scoping and generated resources."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
import yaml

base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from tickets import init,receive

class Tickets(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        init(self.db)
        self.alert=dict(labels=dict(alertname="DampingDistributionShift"),
                        annotations=dict(summary="Review signal",value="3.1"),
                        fingerprint="test",startsAt="2026-12-30T00:00:00Z",status="firing")

    def tearDown(self):
        self.db.close()

    def test_retries_do_not_reopen(self):
        for state in ["firing","firing","resolved","firing"]:
            receive(self.db,dict(self.alert,status=state))
        self.assertEqual(self.db.execute("select state,deliveries,category from issues").fetchall(),
                         [("resolved",4,"retraining review")])

    def test_another_episode(self):
        receive(self.db,self.alert)
        receive(self.db,dict(self.alert,startsAt="2026-12-31T01:00:00Z"))
        self.assertEqual(self.db.execute("select count(*) from issues").fetchone()[0],2)

    def test_invalid_delivery(self):
        with self.assertRaises(ValueError):
            receive(self.db,dict(self.alert,status="unknown"))

class Resources(unittest.TestCase):
    def test_internal_webhook(self):
        items=json.loads(subprocess.check_output([sys.executable,base/"stack.py"]))["items"]
        ports={o["metadata"]["name"]:o["spec"]["ports"][0].get("nodePort") for o in items if o["kind"]=="Service"}
        self.assertEqual(ports,dict(receiver=None,loki=None,grafana=31815,prometheus=31816,tickets=31817,alertmanager=31818))
        for o in items:
            if o["kind"]=="Deployment":
                spec=o["spec"]["template"]["spec"]
                self.assertTrue(spec["securityContext"]["runAsNonRoot"])
                self.assertTrue(spec["containers"][0]["image"].startswith("localhost:15050/"))
                self.assertEqual(spec["automountServiceAccountToken"],o["metadata"]["name"]=="prometheus")

    def test_isolated_canary(self):
        svc,analysis,rollout=list(yaml.safe_load_all((base/"reliability/probe.yaml").read_text()))
        for resource in (svc,analysis,rollout):
            self.assertEqual(resource["metadata"]["namespace"],"spring-canary")
        q=analysis["spec"]["metrics"][0]["provider"]["prometheus"]["query"]
        self.assertEqual(q.count('revision="{{args.hash}}"'),3)
        self.assertEqual(q.count('namespace="spring-canary"'),3)
        self.assertTrue(q.strip().endswith("or vector(1)"))

    def test_reference_consistency(self):
        ref=json.loads((base.parent/"model/reference.json").read_text())
        rules=yaml.safe_load((base/"rules.yml").read_text())["groups"][0]["rules"]
        rule=next(r for r in rules if r.get("alert")=="DampingDistributionShift")
        self.assertEqual(rule["expr"],f"spring:fresh_psi > {ref['threshold']}")
        self.assertEqual(sum(ref["counts"]),20000)

if __name__=="__main__":
    unittest.main()
