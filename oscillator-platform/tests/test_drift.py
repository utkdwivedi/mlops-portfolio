from types import SimpleNamespace
import pytest
from prometheus_client import CollectorRegistry
from app.telemetry import Drift, REF, psi


def test_reference_and_shift():
    assert sum(REF["counts"])==20000
    assert 0<=psi([32]*8)<.01
    assert psi([0]*7+[256])>REF["threshold"]
    with pytest.raises(ValueError):
        psi([31]*8)


def test_non_overlapping():
    r=CollectorRegistry()
    monitor=Drift(r)
    point=SimpleNamespace(damping_ratio=.44)
    monitor.add([point]*255)
    assert r.get_sample_value("oscillator_windows_total")==0
    monitor.add([point])
    assert r.get_sample_value("oscillator_shifted_windows_total")==1
    monitor.add([SimpleNamespace(damping_ratio=.075+.05*i) for i in range(8)]*32)
    assert r.get_sample_value("oscillator_windows_total")==2
    assert r.get_sample_value("oscillator_damping_psi")<.01
    assert r.get_sample_value("oscillator_shifted_windows_total")==1
