"""Confirm that a recently recorded drill and benchmark survived pod replacement."""
from datetime import datetime,timezone
import json
from pathlib import Path
from urllib.parse import urlencode
from drill import fetch,metric

path=Path("evidence/phase4")
drill=json.loads((path/"drift.json").read_text())
old=drill["resolved"]
trace=drill["request_trace"]
runs=json.loads((path/"load.json").read_text())["runs"]
target=next(r for r in runs if r["name"]=="target")
at=int(datetime.fromisoformat(target["started"]).timestamp())+300
query='sum(rate(oscillator_requests_total{namespace="oscillator",code="200"}[30s]))'
recorded=fetch(18516,"/api/v1/query?"+urlencode({"query":query,"time":at}))["data"]["result"]
assert len(recorded)==1 and float(recorded[0]["value"][1])>0
issues=fetch(18517,"/issues")
assert old in issues
log=fetch(18515,"/api/datasources/proxy/uid/spring-loki/loki/api/v1/query_range?"+
          urlencode(dict(query=trace["logql"],start=int(datetime.fromisoformat(drill["started"]).timestamp())*10**9,limit=1)))
assert json.loads(log["data"]["result"][0]["values"][0][1])==trace["event"]
board=fetch(18515,"/api/dashboards/uid/spring-ops")["dashboard"]
assert len(board["panels"])==10
before=set(drill["restored"]["psi"])
after={r["metric"]["pod"] for r in metric('up{namespace="oscillator"} == 1')}
assert len(after)==2 and not before.intersection(after)
result=dict(checked=datetime.now(timezone.utc).isoformat(),original_pods=sorted(before),current_pods=sorted(after),
            available_panels=len(board["panels"]),recovered_issue=old["id"],recovered_request=trace["request_id"],
            historical_throughput=recorded[0]["value"],release=fetch(18514,"/ready")["release"])
(path/"restart.json").write_text(json.dumps(result,indent=2)+"\n")
print(result)
