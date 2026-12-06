"""
Tests for health and config endpoints (Phase 1).
"""

import pytest
from fastapi.testclient import TestClient


def test_health_endpoint(test_client: TestClient):
    """Test GET /api/health returns expected fields."""
    response = test_client.get("/api/health")
    assert response.status_code == 200

    data = response.json()
    assert "status" in data
    assert data["status"] in ["ok", "degraded"]
    assert "uptime_s" in data
    assert data["uptime_s"] >= 0
    assert "versions" in data
    assert "python" in data["versions"]
    assert "numpy" in data["versions"]
    assert "torch" in data["versions"]
    assert "centroid_backend" in data
    assert data["centroid_backend"] in ["c_ext", "python"]
    assert "models_loaded" in data
    assert isinstance(data["models_loaded"], dict)
    assert "device" in data


def test_config_get_endpoint(test_client: TestClient):
    """Test GET /api/config returns full config."""
    response = test_client.get("/api/config")
    assert response.status_code == 200

    config = response.json()
    # Check key sections exist
    assert "sim" in config
    assert "turbulence" in config
    assert "noise" in config
    assert "reconstruction" in config
    assert "actuator" in config
    assert "paths" in config

    # Check some critical values
    assert "n_subapertures" in config["sim"]
    assert "r0_m" in config["turbulence"]
    assert "n_actuators" in config["actuator"]


def test_config_put_whitelist_r0(test_client: TestClient):
    """Test PUT /api/config with r0_m (whitelisted)."""
    # Get initial config
    get_resp = test_client.get("/api/config")
    initial_r0 = get_resp.json()["turbulence"]["r0_m"]

    # Update r0
    new_r0 = initial_r0 * 2.0
    response = test_client.put(
        "/api/config",
        json={"updates": {"turbulence": {"r0_m": new_r0}}}
    )
    assert response.status_code == 200

    data = response.json()
    assert "changed" in data
    # Should report the change
    assert data["config"]["turbulence"]["r0_m"] == new_r0


def test_config_put_control_method(test_client: TestClient):
    """Test PUT /api/config with control_method (whitelisted)."""
    response = test_client.put(
        "/api/config",
        json={"updates": {"control_method": "lqg"}}
    )
    assert response.status_code == 200

    # Verify the update took
    config = test_client.get("/api/config").json()
    assert config["control_method"] == "lqg"


def test_config_put_nested_turbulence(test_client: TestClient):
    """Test PUT /api/config with nested turbulence parameters."""
    response = test_client.put(
        "/api/config",
        json={"updates": {"turbulence": {"layer_cn2_weights": [0.5, 0.3, 0.2]}}}
    )
    assert response.status_code == 200

    config = test_client.get("/api/config").json()
    assert config["turbulence"]["layer_cn2_weights"] == [0.5, 0.3, 0.2]


def test_root_endpoint(test_client: TestClient):
    """Test root endpoint."""
    response = test_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "app" in data
    assert "docs" in data
    assert data["docs"] == "/docs"
