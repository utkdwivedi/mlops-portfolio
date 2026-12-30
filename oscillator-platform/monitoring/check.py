"""Verify actual data sources and dashboard queries through the local endpoints."""
from drill import fetch,log_probe,metric

def main():
    assert fetch(18514,"/ready")["release"]=="1.2.0"
    board=fetch(18515,"/api/dashboards/uid/spring-ops")["dashboard"]
    assert len(board["panels"])>=10
    assert fetch(18515,"/api/health")["database"]=="ok"
    assert len(metric('up{namespace="oscillator"} == 1'))==2
    assert len(metric('up{job="observability"} == 1'))==3
    rules=fetch(18516,"/api/v1/rules")["data"]["groups"]
    assert any(r["name"]=="DampingDistributionShift" for g in rules for r in g["rules"])
    for g in rules:
        for rule in g["rules"]:
            assert rule["health"]=="ok",rule
    for p in board["panels"]:
        if p["datasource"]["uid"]=="spring-prom":
            for t in p["targets"]:
                metric(t["expr"])
    assert isinstance(fetch(18517,"/issues"),list)
    assert isinstance(fetch(18518,"/api/v2/alerts"),list)
    print("Grafana queries, alert rules, services and two replicas verified")
    print(log_probe())

if __name__=="__main__":
    main()
