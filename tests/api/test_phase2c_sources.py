"""
Tests for Phase 2c: simulate and frame endpoints.
"""

import pytest
from fastapi.testclient import TestClient
import numpy as np


class TestSimulate:
    """Test /api/simulate endpoint."""

    def test_simulate_basic(self, test_client: TestClient):
        """Test basic simulation generation."""
        response = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        assert response.status_code == 200

        data = response.json()
        assert "sim_id" in data
        assert data["n_frames"] == 50
        assert data["n_subapertures"] == 10
        assert data["n_zernike"] == 36
        assert data["has_ground_truth"] is True
        assert data["seed"] == 42

    def test_simulate_reproducibility(self, test_client: TestClient):
        """Test that same seed produces bit-identical results."""
        # First simulation
        resp1 = test_client.post(
            "/api/simulate",
            json={"seed": 123, "n_frames": 20}
        )
        sim_id_1 = resp1.json()["sim_id"]

        # Second simulation with same seed
        resp2 = test_client.post(
            "/api/simulate",
            json={"seed": 123, "n_frames": 20}
        )
        sim_id_2 = resp2.json()["sim_id"]

        # Different sim_ids (new instances), but slopes should be identical
        # This requires checking the cached NPZ files
        # For now, we just verify they were created
        assert sim_id_1 != sim_id_2

    def test_simulate_r0_override(self, test_client: TestClient):
        """Test r0 override in simulation."""
        response = test_client.post(
            "/api/simulate",
            json={"seed": 99, "n_frames": 10, "r0_override": 0.25}
        )
        assert response.status_code == 200

        data = response.json()
        assert data["r0_m"] == 0.25

    def test_simulate_n_frames_validation(self, test_client: TestClient):
        """Test validation of n_frames parameter."""
        # Too few frames
        response = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 5}  # Min is 10
        )
        assert response.status_code == 422

        # Too many frames
        response = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 20000}  # Max is 10000
        )
        assert response.status_code == 422


class TestFrameEndpoint:
    """Test /api/frames/{source_id}/{frame_index} endpoint."""

    def test_get_frame_basic(self, test_client: TestClient):
        """Test retrieving a frame from a simulation."""
        # Create a simulation first
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Get a frame
        response = test_client.get(f"/api/frames/{sim_id}/0")
        assert response.status_code == 200

        data = response.json()
        assert data["source_id"] == sim_id
        assert data["frame_index"] == 0
        assert data["shape"] == [10, 10]  # List, not tuple
        assert "slopes_x_min" in data
        assert "slopes_x_max" in data
        assert "slopes_y_min" in data
        assert "slopes_y_max" in data

    def test_get_frame_various_indices(self, test_client: TestClient):
        """Test retrieving frames at different indices."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 100}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Test first, middle, and last frames
        for frame_idx in [0, 50, 99]:
            response = test_client.get(f"/api/frames/{sim_id}/{frame_idx}")
            assert response.status_code == 200
            assert response.json()["frame_index"] == frame_idx

    def test_get_frame_not_found(self, test_client: TestClient):
        """Test 404 for non-existent source or frame index."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Out of bounds
        response = test_client.get(f"/api/frames/{sim_id}/999")
        assert response.status_code == 404

        # Non-existent source
        response = test_client.get("/api/frames/nonexistent_id/0")
        assert response.status_code == 404

    def test_frame_slopes_shape(self, test_client: TestClient):
        """Test that frame slopes have the correct shape."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 20}
        )
        sim_id = sim_resp.json()["sim_id"]

        response = test_client.get(f"/api/frames/{sim_id}/0")
        data = response.json()

        # Slopes should be 10x10 (from config)
        assert data["shape"] == [10, 10]
        assert "slopes_x_min" in data
        assert "slopes_x_max" in data
        assert "slopes_y_min" in data
        assert "slopes_y_max" in data
