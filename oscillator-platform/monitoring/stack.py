"""Render the offline Kubernetes stack. Apply with scripts/monitor.sh."""
from pathlib import Path
import hashlib
import json

base=Path(__file__).resolve().parent
images=json.loads((base/"images.json").read_text())
NS="spring-monitor"
items=[]


def put(kind,name,namespace=NS,version="v1",**fields):
    meta={"name":name}
    if namespace:
        meta["namespace"]=namespace
    items.append(dict(kind=kind,apiVersion=version,metadata=meta,**fields))


put("ServiceAccount","spring-scraper")
for ns in ("oscillator","spring-canary"):
    rbac="rbac.authorization.k8s.io/v1"
    put("Role","spring-scrape",ns,rbac,rules=[dict(apiGroups=[""],resources=["pods"],verbs=["list","watch","get"])])
    put("RoleBinding","spring-scrape",ns,rbac,roleRef=dict(apiGroup=rbac.split("/")[0],kind="Role",name="spring-scrape"),
        subjects=[dict(kind="ServiceAccount",name="spring-scraper",namespace=NS)])


def service(name,img,port,node,files,check,args,uid=65534,memory=320,env=None,storage="1Gi"):
    match={"app.kubernetes.io/name":name}
    files={f:(base/f).read_text() for f in files}
    checksum=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    conf={f.split("/")[-1]:v for f,v in files.items()}
    put("ConfigMap",name,data=conf)
    put("PersistentVolumeClaim",name,spec=dict(accessModes=["ReadWriteOnce"],storageClassName="local-path",
        resources={"requests":{"storage":storage}}))
    svc=[dict(name="http",port=port,targetPort=port)]
    if node:
        svc[0]["nodePort"]=node
    put("Service",name,spec=dict(selector=match,ports=svc,type="NodePort" if node else "ClusterIP"))
    if name=="tickets":
        put("Service","receiver",spec=dict(selector=match,ports=[dict(port=8081,targetPort=8081)]))
    paths={}
    if name=="grafana":
        paths={"sources.yaml":"datasources/sources.yaml","provider.yaml":"dashboards/provider.yaml",
               "spring.json":"boards/spring.json"}
    mounts=[dict(name="config",mountPath="/cfg",readOnly=True),dict(name="store",mountPath="/store"),
            dict(name="tmp",mountPath="/tmp")]
    volumes=[dict(name="config",configMap=dict(name=name,items=[dict(key=k,path=paths.get(k,k)) for k in conf])),
             dict(name="store",persistentVolumeClaim=dict(claimName=name)),dict(name="tmp",emptyDir={})]
    settings=dict(runAsNonRoot=True,runAsUser=uid,runAsGroup=uid,fsGroup=uid,
                  seccompProfile=dict(type="RuntimeDefault"))
    c=dict(name=name,image=images[img]["local"],imagePullPolicy="IfNotPresent",
           ports=[dict(name="http",containerPort=port)],volumeMounts=mounts,
           securityContext=dict(allowPrivilegeEscalation=False,capabilities=dict(drop=["ALL"])),
           readinessProbe=dict(httpGet=dict(path=check,port=port),periodSeconds=4,timeoutSeconds=2),
           resources=dict(requests=dict(cpu="40m",memory="64Mi"),limits=dict(cpu="1",memory=str(memory)+"Mi")))
    if args:
        c["args"]=args
    if name=="tickets":
        c["command"]=["python","/cfg/tickets.py"]
    if env:
        c["env"]=[dict(name=k,value=v) for k,v in env.items()]
        c["env"].append(dict(name="GF_SECURITY_ADMIN_PASSWORD",valueFrom=dict(secretKeyRef=dict(name="grafana-login",key="password"))))
    spec=dict(automountServiceAccountToken=name=="prometheus",containers=[c],securityContext=settings,volumes=volumes)
    if name=="prometheus":
        spec["serviceAccountName"]="spring-scraper"
    put("Deployment",name,version="apps/v1",spec=dict(replicas=1,selector=dict(matchLabels=match),
        strategy={"type":"Recreate"},template=dict(metadata=dict(labels=match,annotations={"config-sha":checksum}),spec=spec)))


service("prometheus","prom",9090,31816,["prometheus.yml","rules.yml"],"/-/ready",
        ["--config.file=/cfg/prometheus.yml","--storage.tsdb.path=/store","--storage.tsdb.retention.time=7d",
         "--storage.tsdb.retention.size=800MB","--query.lookback-delta=15s"],memory=512,storage="2Gi")
service("loki","loki",3100,None,["loki.yml"],"/ready",["-config.file=/cfg/loki.yml"],uid=10001,memory=512,storage="3Gi")
service("alertmanager","am",9093,31818,["alertmanager.yml"],"/-/ready",
        ["--config.file=/cfg/alertmanager.yml","--storage.path=/store","--cluster.listen-address="],memory=192)
service("tickets","tickets",8080,31817,["tickets.py"],"/ready",[],uid=10001,memory=128)
service("grafana","grafana",3000,31815,["grafana/sources.yaml","grafana/provider.yaml","grafana/spring.json"],
        "/api/health",[],uid=472,memory=512,env={
        "GF_PATHS_DATA":"/store","GF_PATHS_PLUGINS":"/store/plugins","GF_PATHS_LOGS":"/tmp",
        "GF_PATHS_PROVISIONING":"/cfg","GF_AUTH_ANONYMOUS_ENABLED":"true","GF_AUTH_ANONYMOUS_ORG_ROLE":"Viewer",
        "GF_USERS_ALLOW_SIGN_UP":"false","GF_ANALYTICS_REPORTING_ENABLED":"false","GF_ANALYTICS_CHECK_FOR_UPDATES":"false",
        "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES":"false","GF_PLUGINS_PREINSTALL_DISABLED":"true",
        "GF_NEWS_NEWS_FEED_ENABLED":"false","GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH":"/cfg/boards/spring.json",
        "GF_SERVER_ROOT_URL":"http://127.0.0.1:18515/"})
print(json.dumps({"apiVersion":"v1","kind":"List","items":items}))
