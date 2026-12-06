"""
Tests for Phase 2b: estimate endpoint and Phase 2d: actuators endpoint.
"""

import pytest
from fastapi.testclient import TestClient


class TestEstimate:
    """Test /api/estimate endpoint."""

    def test_estimate_basic(self, test_client: TestClient):
        """Test basic r0 and tau0 estimation."""
        # Create simulation with known parameters
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 100, "r0_override": 0.15}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Estimate parameters
        response = test_client.post(
            "/api/estimate",
            json={
                "source_id": sim_id,
                "frame_start": 0,
                "frame_end": 99,
                "method": "svd"
            }
        )
        assert response.status_code == 200

        data = response.json()
        assert "r0_m" in data
        assert "tau0_s" in data
        assert "tau0_direct_s" in data
        assert "wind_speed_ms" in data
        assert "greenwood_freq_hz" in data
        assert "per_mode_tau0_s" in data
        assert "psd_frequencies_hz" in data
        assert "psd_values" in data
        assert data["data_source"] == "synthetic"
        assert data["n_frames_used"] == 100

        # Check that r0 is recovered within reasonable tolerance
        assert 0.05 < data["r0_m"] < 0.5  # Reasonable range

    def test_estimate_frame_range_too_short(self, test_client: TestClient):
        """Test 422 error when frame range is too short."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Try with only 10 frames (minimum is 20)
        response = test_client.post(
            "/api/estimate",
            json={
                "source_id": sim_id,
                "frame_start": 0,
                "frame_end": 9,
                "method": "svd"
            }
        )
        assert response.status_code == 422
        assert "too short" in response.json()["error"]["message"].lower()


class TestActuators:
    """Test /api/actuators endpoint."""

    def test_actuators_basic(self, test_client: TestClient):
        """Test actuator command generation."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        response = test_client.post(
            "/api/actuators",
            json={"source_id": sim_id, "frame_index": 0, "method": "svd"}
        )
        assert response.status_code == 200

        data = response.json()
        assert "actuator_commands_um" in data
        assert "actuator_commands_m" in data
        assert "actuator_positions_x" in data
        assert "actuator_positions_y" in data
        assert "n_actuators" in data
        assert "clipped_flags" in data
        assert "stroke_limit_um" in data
        assert "coupling" in data
        assert data["data_source"] == "synthetic"

        # Check dimensions
        n_act = data["n_actuators"]
        assert len(data["actuator_commands_um"]) == n_act
        assert len(data["actuator_commands_m"]) == n_act
        assert len(data["actuator_positions_x"]) == n_act
        assert len(data["actuator_positions_y"]) == n_act
        assert len(data["clipped_flags"]) == n_act

    def test_actuators_clipping(self, test_client: TestClient):
        """Test that stroke clipping is detected."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        response = test_client.post(
            "/api/actuators",
            json={"source_id": sim_id, "frame_index": 0, "method": "svd"}
        )
        data = response.json()

        # Check that n_clipped matches the count of True in clipped_flags
        assert data["n_clipped"] == sum(data["clipped_flags"])
        assert data["n_clipped"] >= 0
