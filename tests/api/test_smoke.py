"""Smoke tests for the web API. Fast — no CNN/temporal checkpoints loaded."""

import pytest
from fastapi.testclient import TestClient

from api.app import create_app


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["n_actuators"] > 0
    assert body["n_zernike"] == 36


def test_config(client):
    r = client.get("/api/config")
    assert r.status_code == 200
    assert r.json()["sim"]["n_subapertures"] == 10


def test_simulate_and_reconstruct(client):
    sim = client.post("/api/simulate", json={"n_frames": 3, "seed": 1})
    assert sim.status_code == 200
    sid = sim.json()["source_id"]

    rec = client.post("/api/reconstruct",
                      json={"source_id": sid, "frame_index": 0, "method": "svd"})
    assert rec.status_code == 200
    body = rec.json()
    assert 0.0 <= body["strehl"] <= 1.0
    assert body["rms_wfe_nm"] >= 0.0

    # phase maps are downsampled to 64x64 for transport
    assert len(body["phase_recon"]) == 64


def test_reconstruct_unknown_source_is_404(client):
    r = client.post("/api/reconstruct",
                    json={"source_id": "nope", "frame_index": 0, "method": "svd"})
    assert r.status_code == 404


def test_estimate_is_json_safe(client):
    # Regression: tau0_direct_s is infinite when the wind estimate is 0, which
    # Starlette cannot serialise -> the endpoint used to return a 500.
    sim = client.post("/api/simulate", json={"n_frames": 8, "seed": 5})
    r = client.post("/api/estimate", json={"source_id": sim.json()["source_id"]})
    assert r.status_code == 200
    body = r.json()
    assert "r0_m" in body
    assert all(v is None or isinstance(v, (int, float)) for v in body.values())
