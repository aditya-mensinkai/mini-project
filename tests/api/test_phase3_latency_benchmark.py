"""
Tests for Phase 3: latency and benchmark endpoints.
"""

import pytest
from fastapi.testclient import TestClient


class TestLatency:
    """Test /api/latency endpoint."""

    @pytest.mark.perf
    def test_latency_basic(self, test_client: TestClient):
        """Test basic latency measurement."""
        response = test_client.get("/api/latency?n_runs=10&warmup_runs=2")
        assert response.status_code == 200

        data = response.json()
        assert "paths" in data
        assert "hardware" in data
        assert "scope" in data
        assert "measured_at" in data
        assert "target_ms" in data
        assert data["target_ms"] == 10

        # Check hardware info
        hw = data["hardware"]
        assert "cpu_model" in hw
        assert "cores" in hw
        assert hw["cores"] > 0
        assert "os" in hw
        assert "python_version" in hw

    @pytest.mark.perf
    def test_latency_statistics(self, test_client: TestClient):
        """Test that latency statistics are ordered correctly."""
        response = test_client.get("/api/latency?n_runs=20&warmup_runs=2")
        assert response.status_code == 200

        data = response.json()

        # Check at least one path is available
        available_paths = [p for p in data["paths"] if p.get("available", True)]
        assert len(available_paths) > 0

        # For available paths, check ordering
        for path in available_paths:
            if "metrics" in path:
                metrics = path["metrics"]
                for stage_name, stage_metrics in metrics.items():
                    # Verify p50 <= p95 <= p99 <= max
                    assert stage_metrics["p50"] <= stage_metrics["p95"]
                    assert stage_metrics["p95"] <= stage_metrics["p99"]
                    assert stage_metrics["p99"] <= stage_metrics["max"]
                    assert stage_metrics["n"] == 20


class TestBenchmark:
    """Test /api/benchmark endpoint."""

    def test_benchmark_basic(self, test_client: TestClient):
        """Test benchmark results reading."""
        response = test_client.get("/api/benchmark")
        assert response.status_code == 200

        data = response.json()
        assert "files" in data
        assert "summaries" in data
        assert "missing_files" in data
        assert "possibly_stale" in data

        # Check that expected structure is present
        assert isinstance(data["files"], list)
        assert isinstance(data["summaries"], dict)
        assert isinstance(data["missing_files"], list)

    def test_benchmark_file_metadata(self, test_client: TestClient):
        """Test that file metadata is present."""
        response = test_client.get("/api/benchmark")
        data = response.json()

        # For each present file, check metadata
        for file_meta in data["files"]:
            assert "name" in file_meta
            assert "mtime_iso" in file_meta
            assert "size" in file_meta
            assert "sha256_prefix" in file_meta
            assert file_meta["size"] > 0
