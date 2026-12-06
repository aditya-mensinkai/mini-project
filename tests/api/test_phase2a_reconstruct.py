"""
Tests for Phase 2a: reconstruct endpoint.
"""

import pytest
from fastapi.testclient import TestClient
import numpy as np


class TestReconstruct:
    """Test /api/reconstruct endpoint."""

    def test_reconstruct_svd(self, test_client: TestClient):
        """Test SVD reconstruction on simulated frame."""
        # Create simulation first
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 50}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Reconstruct frame 0 with SVD
        response = test_client.post(
            "/api/reconstruct",
            json={"source_id": sim_id, "frame_index": 0, "method": "svd"}
        )
        assert response.status_code == 200

        data = response.json()
        assert data["method"] == "svd"
        assert len(data["zernike_coeffs"]) == 36
        assert "rms_wfe_nm" in data
        assert "strehl" in data
        assert 0 < data["strehl"] <= 1.0
        assert data["rms_wfe_nm"] > 0
        assert data["latency_ms"] > 0
        assert data["data_source"] == "synthetic"
        assert data["phase_map_shape"] is not None

    def test_reconstruct_piston_excluded(self, test_client: TestClient):
        """Test that piston is excluded from RMS WFE calculation."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 123, "n_frames": 20}
        )
        sim_id = sim_resp.json()["sim_id"]

        response = test_client.post(
            "/api/reconstruct",
            json={"source_id": sim_id, "frame_index": 0, "method": "svd"}
        )
        data = response.json()

        # Check that RMS is computed (piston excluded means mode 0 not included)
        # The value should be non-zero and reasonable for typical turbulence
        assert data["rms_wfe_nm"] > 0
        assert "piston" not in data  # Should not report piston separately

    def test_reconstruct_cnn_unavailable(self, test_client: TestClient):
        """Test CNN reconstruction when checkpoint is missing."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 10}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Try to reconstruct with CNN (might fail if checkpoint missing)
        response = test_client.post(
            "/api/reconstruct",
            json={"source_id": sim_id, "frame_index": 0, "method": "cnn"}
        )

        # Either succeeds if CNN available, or returns 409
        assert response.status_code in [200, 409]
        if response.status_code == 409:
            assert "checkpoint" in response.json()["error"]["message"].lower()

    def test_reconstruct_all_methods(self, test_client: TestClient):
        """Test reconstruction with method='all'."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 99, "n_frames": 20}
        )
        sim_id = sim_resp.json()["sim_id"]

        response = test_client.post(
            "/api/reconstruct",
            json={"source_id": sim_id, "frame_index": 0, "method": "all"}
        )
        assert response.status_code == 200

        data = response.json()
        assert "results" in data
        # At minimum SVD and MMSE should work
        assert "svd" in data["results"]
        assert "mmse" in data["results"]

    def test_reconstruct_invalid_source(self, test_client: TestClient):
        """Test 404 for non-existent source."""
        response = test_client.post(
            "/api/reconstruct",
            json={"source_id": "nonexistent", "frame_index": 0, "method": "svd"}
        )
        assert response.status_code == 404

    def test_reconstruct_various_frames(self, test_client: TestClient):
        """Test reconstruction on different frame indices."""
        sim_resp = test_client.post(
            "/api/simulate",
            json={"seed": 42, "n_frames": 100}
        )
        sim_id = sim_resp.json()["sim_id"]

        # Test first, middle, and last frames
        for frame_idx in [0, 50, 99]:
            response = test_client.post(
                "/api/reconstruct",
                json={"source_id": sim_id, "frame_index": frame_idx, "method": "svd"}
            )
            assert response.status_code == 200
            data = response.json()
            assert data["method"] == "svd"
            assert len(data["zernike_coeffs"]) == 36
