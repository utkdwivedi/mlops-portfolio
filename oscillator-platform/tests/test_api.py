import sqlite3
from pathlib import Path
import numpy as np
import onnxruntime as ort
import pytest
from fastapi.testclient import TestClient
from app.main import app, META, VERSION, ROOT, load_model

point = dict(time_s=1.25, damping_ratio=.2, omega_rad_s=1.4)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REQUEST_DB", str(tmp_path / "requests.db"))
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/health").status_code == 200
    data = client.get("/ready").json()
    assert data["sha256"] == META["sha256"]
    assert data["mlflow_run"] == META["mlflow_run"]
    app.state.model = None
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200
    assert client.post("/predict", json=point).status_code == 503


def test_corrupt(tmp_path, monkeypatch):
    bad = tmp_path / "bad.onnx"
    bad.write_bytes(b"tamper")
    monkeypatch.setenv("MODEL_PATH", str(bad))
    with pytest.raises(ValueError, match="checksum"):
        with TestClient(app):
            pass
    with pytest.raises(FileNotFoundError):
        load_model(tmp_path / "missing")


def test_results(client):
    pts = [point, dict(time_s=0,damping_ratio=.05,omega_rad_s=.8),
           dict(time_s=6,damping_ratio=.45,omega_rad_s=1.8)]
    sess = ort.InferenceSession(str(ROOT/"model/spring.onnx"), providers=["CPUExecutionProvider"])
    expected = sess.run(None, {"t_zeta_omega":np.array([list(p.values()) for p in pts], np.float32)})[0]
    r = client.post("/predict/batch", json={"points":pts})
    assert r.status_code == 200 and r.json()["model_version"] == VERSION
    assert len(r.headers["X-Request-ID"]) == 32
    actual = [[p["displacement_m"],p["velocity_m_s"]] for p in r.json()["predictions"]]
    np.testing.assert_allclose(actual, expected, atol=1e-6)
    np.testing.assert_allclose(actual[1], [1,0], atol=1e-6)
    v = client.post("/predict", json=point).json()["predictions"][0]
    np.testing.assert_allclose([v["displacement_m"],v["velocity_m_s"]], expected[0], atol=1e-6)


@pytest.mark.parametrize("data", [{},None,dict(point, time_s=-.01),dict(point,time_s=6.1),
     dict(point,damping_ratio=.049),dict(point,damping_ratio=.5),dict(point,omega_rad_s=.7),
     dict(point,omega_rad_s=2),dict(point,omega_rad_s="1.2"),dict(point,time_s=True),dict(point,extra=1)])
def test_invalid(client,data):
    assert client.post("/predict",json=data).status_code==422


def test_batch_bounds(client):
    for n,code in [(0,422),(1024,200),(1025,422)]:
        assert client.post("/predict/batch",json={"points":[point]*n}).status_code==code


def test_analytics(client,tmp_path):
    client.post("/predict",json=dict(point,time_s=0))
    client.post("/predict",json={})
    metrics = client.get("/metrics").text
    assert 'oscillator_requests_total{code="422"' in metrics
    assert 'oscillator_request_duration_seconds_bucket' in metrics
    with sqlite3.connect(tmp_path/"requests.db") as db:
        db.execute("UPDATE requests SET ts='2026-01-01 00:00:00'")
        a,b = [stmt for stmt in (ROOT/"sql/analytics.sql").read_text().split(";") if stmt.strip()]
        assert db.execute(a).fetchall()==[("2026-01-01 00:00",VERSION,2,50.,1)]
        assert db.execute(b).fetchall()==[(VERSION,"positive",1)]


def test_explorer(client):
    page = client.get("/")
    assert page.status_code == 200 and "Damped oscillator" in page.text
    assert "/predict/batch" in page.text
