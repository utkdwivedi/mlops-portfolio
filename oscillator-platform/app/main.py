"""CPU inference for the Phase 2 damped spring. No network access at startup."""
import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import onnxruntime as ort
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, FileResponse
from pydantic import BaseModel, ConfigDict, Field
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from .telemetry import Drift, LogForwarder

ROOT = Path(__file__).resolve().parent.parent
META = json.loads((ROOT / "model/manifest.json").read_text())
VERSION = META["version"]
REG = CollectorRegistry()
DRIFT = Drift(REG)
FORWARD = LogForwarder(REG)
COUNT = Counter("oscillator_requests", "Prediction requests", ["code", "version"], registry=REG)
LATENCY = Histogram("oscillator_request_duration_seconds", "Prediction latency", ["version"],
                    buckets=(.001, .0025, .005, .01, .025, .05, .1, .12, .25, .5, 1, 2), registry=REG)
FEATURE = Histogram("oscillator_damping_ratio", "Observed damping ratios",
                    buckets=(.05,.10,.15,.20,.25,.30,.35,.40,.45), registry=REG)
log = logging.getLogger("uvicorn.error")


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    time_s: float = Field(ge=0, le=6)
    damping_ratio: float = Field(ge=.05, le=.45)
    omega_rad_s: float = Field(ge=.8, le=1.8)


class Prediction(BaseModel):
    displacement_m: float
    velocity_m_s: float


class Result(BaseModel):
    model_version: str
    predictions: list[Prediction]


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[Point] = Field(min_length=1, max_length=1024)


def load_model(path):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != META["sha256"]:
        raise ValueError("ONNX checksum mismatch")
    opts = ort.SessionOptions()
    opts.inter_op_num_threads = opts.intra_op_num_threads = 1
    session = ort.InferenceSession(data, sess_options=opts, providers=["CPUExecutionProvider"])
    inputs, outputs = session.get_inputs(), session.get_outputs()
    if (len(inputs), inputs[0].name, inputs[0].shape[-1], inputs[0].type,
        len(outputs), outputs[0].name, outputs[0].shape[-1]) != (1, META["input"], 3, "tensor(float)", 1, META["output"], 2):
        raise ValueError("ONNX contract mismatch")
    x = np.array([[0, .2, 1.]], dtype=np.float32)
    np.testing.assert_allclose(session.run(None, {META["input"]: x})[0], [[1, 0]], atol=1e-6)
    return session


class Ledger:
    """Optional local analytics. A Kubernetes replica has independent ephemeral storage."""
    def __init__(self, filename):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(filename, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS requests (
            id TEXT PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, version TEXT,
            code INTEGER, elapsed_ms REAL, n INTEGER, mean_position_m REAL)""")

    def record(self, rid, code, ms, count, position):
        with self.lock, self.db:
            self.db.execute("INSERT INTO requests(id,version,code,elapsed_ms,n,mean_position_m) VALUES (?,?,?,?,?,?)",
                            (rid, VERSION, code, ms, count, position))


@asynccontextmanager
async def lifespan(app):
    app.state.model = None
    db = os.environ.get("REQUEST_DB")
    app.state.ledger = Ledger(db) if db else None
    try:
        app.state.model = load_model(os.environ.get("MODEL_PATH", ROOT / "model/spring.onnx"))
        FORWARD.start(os.getenv("LOKI_URL"), os.getenv("HOSTNAME","local"),
                      os.getenv("RELEASE","local"), os.getenv("SCOPE","stable"))
        yield
    finally:
        FORWARD.close()
        app.state.model = None
        if app.state.ledger:
            app.state.ledger.db.close()


app = FastAPI(title="Damped oscillator", version=VERSION, lifespan=lifespan)


@app.middleware("http")
async def observe(request: Request, call_next):
    if request.url.path not in ("/predict", "/predict/batch"):
        return await call_next(request)
    started, rid, code = time.perf_counter(), uuid.uuid4().hex, 500
    try:
        res = await call_next(request)
        code = res.status_code
        res.headers["X-Request-ID"] = rid
        return res
    finally:
        elapsed = time.perf_counter() - started
        COUNT.labels(str(code), VERSION).inc()
        LATENCY.labels(VERSION).observe(elapsed)
        n = getattr(request.state, "n", 0)
        event=json.dumps(dict(request_id=rid, path=request.url.path, code=code,
                              model_version=VERSION, count=n, duration_ms=round(elapsed*1000, 4)))
        log.info(event)
        FORWARD.emit(event)
        ledger = getattr(request.app.state, "ledger", None)
        if ledger:
            try:
                ledger.record(rid, code, elapsed*1000, n, getattr(request.state, "mean", None))
            except sqlite3.Error:
                log.exception("Request analytics unavailable")


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready(request: Request):
    if getattr(request.app.state, "model", None) is None:
        raise HTTPException(503, "Model unavailable")
    return {"status": "ready", "model_version": VERSION, "sha256": META["sha256"],
            "mlflow_run": META["mlflow_run"], "release": os.getenv("RELEASE", "local")}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(REG), media_type=CONTENT_TYPE_LATEST)


def run(points, request):
    ready(request)
    p = np.array([(a.time_s, a.damping_ratio, a.omega_rad_s) for a in points], dtype=np.float32)
    out = request.app.state.model.run([META["output"]], {META["input"]: p})[0]
    if out.shape != (len(points), 2) or not np.isfinite(out).all():
        raise HTTPException(503, "Invalid model response")
    request.state.n = len(points)
    request.state.mean = float(out[:, 0].mean())
    DRIFT.add(points)
    for a in points:
        FEATURE.observe(a.damping_ratio)
    return Result(model_version=VERSION, predictions=[
        Prediction(displacement_m=float(x), velocity_m_s=float(v)) for x, v in out])


@app.post("/predict", response_model=Result)
def predict(point: Point, request: Request):
    return run([point], request)


@app.post("/predict/batch", response_model=Result)
def batch(payload: Batch, request: Request):
    return run(payload.points, request)


@app.get("/", include_in_schema=False)
def explorer():
    return FileResponse(ROOT/"app/index.html", headers={"Cache-Control": "no-store"})
