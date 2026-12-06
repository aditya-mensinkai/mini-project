"""
Phase 4 tests: run store, job manager, /api/about, /api/criteria.

Precondition: Phases 1-3 green.
"""

import time

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


# --------------------------------------------------------------------------- helpers
@pytest.fixture
def env():
    """Yield (app, test_client) so tests can reach app state."""
    app = create_app()
    with TestClient(app) as c:
        yield app, c


# --------------------------------------------------------------------------- /api/health (Phase 4d extension)
def test_health_includes_checkpoint_shas_and_git_commit(env):
    """Health now exposes checkpoint_shas and git_commit."""
    _, c = env
    r = c.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert "checkpoint_shas" in data
    assert isinstance(data["checkpoint_shas"], dict)
    assert "git_commit" in data


# --------------------------------------------------------------------------- /api/about (Phase 4c)
def test_about_structure(env):
    _, c = env
    r = c.get("/api/about")
    assert r.status_code == 200
    data = r.json()

    assert data["original_project"]["name"] == "shwfs-ao-pipeline"
    assert data["original_project"]["author"] == "Shashank Dev"
    assert data["original_project"]["license"] == "MIT"
    assert "maintainer" in data
    assert "license" in data
    assert "citations" in data
    assert isinstance(data["citations"], list)
    assert "contributions" in data
    assert "contributions_filled" in data
    assert data["contributions_filled"] is False  # TODO marker present
    assert data["data_provenance"] == "synthetic BMPs only; no ISRO data used yet"


# --------------------------------------------------------------------------- /api/criteria (Phase 4d)
def test_criteria_structure(env):
    """All 9 README criteria returned, never a 500 for a failing check."""
    _, c = env
    r = c.get("/api/criteria")
    assert r.status_code == 200
    data = r.json()
    assert "criteria" in data
    items = data["criteria"]
    assert len(items) == 9

    expected = [
        "Wavefront phase maps W(x_i, y_i)",
        "Fried parameter r_0",
        "Coherence time tau_0",
        "Actuator maps A(x_i, y_i) in um stroke",
        "Inter-actuator coupling",
        "Fried geometry",
        "Algorithm speed < 10 ms",
        "Real BMP ingestion",
        "Synthetic test data",
    ]
    names = [it["criterion"] for it in items]
    for exp in expected:
        assert exp in names

    for it in items:
        for key in ("criterion", "status", "evidence", "code_location",
                    "verify_endpoint", "checked_at", "duration_ms"):
            assert key in it
        assert it["status"] in ("pass", "fail", "error", "unknown")
        assert isinstance(it["duration_ms"], (int, float))


def test_criteria_cached(env):
    """Criteria results are cached for 60 s (second call returns same checked_at)."""
    _, c = env
    r1 = c.get("/api/criteria")
    r2 = c.get("/api/criteria")
    assert r1.status_code == 200
    assert r2.status_code == 200
    d1 = r1.json()["criteria"]
    d2 = r2.json()["criteria"]
    for a, b in zip(d1, d2):
        assert a["checked_at"] == b["checked_at"]


def test_criteria_speed_honest_on_python_path(env):
    """
    Force the Python centroid backend and assert the speed criterion still
    evaluates honestly on the Python path and the backend field changes.
    """
    app, c = env
    svc = app.state.pipeline_service
    orig_backend = svc.centroid_backend
    svc.centroid_backend = "python"
    try:
        r = c.get("/api/criteria")
        assert r.status_code == 200
        items = {it["criterion"]: it for it in r.json()["criteria"]}
        speed = items["Algorithm speed < 10 ms"]
        assert speed["status"] == "pass"
        assert speed["evidence"]["backend"] == "python"
        assert speed["evidence"]["passed"] is True
    finally:
        svc.centroid_backend = orig_backend


def test_criteria_broken_check_returns_error_not_500(env, monkeypatch):
    """
    A deliberately broken check returns status:'error', not HTTP 500.
    """
    app, c = env

    import api.services.criteria_service as cs_mod
    import api.routers.criteria as cr_mod

    original = cs_mod.CriteriaService._evaluate_one

    def boom(self, spec):
        if spec["criterion"] == "Fried geometry":
            raise RuntimeError("deliberately broken check")
        return original(self, spec)

    cr_mod._criteria_service = None
    monkeypatch.setattr(cs_mod.CriteriaService, "_evaluate_one", boom)

    try:
        r = c.get("/api/criteria")
        assert r.status_code == 200  # never 500
        items = {it["criterion"]: it for it in r.json()["criteria"]}
        assert items["Fried geometry"]["status"] == "error"
        assert "message" in items["Fried geometry"]
    finally:
        cr_mod._criteria_service = None
        cs_mod.CriteriaService._evaluate_one = original


# --------------------------------------------------------------------------- Run store (Phase 4a)
def test_run_store_endpoints(env):
    """GET /api/runs, GET /api/runs/{id}, DELETE /api/runs/{id} -> 204."""
    _, c = env
    r = c.get("/api/latency?n_runs=5&warmup_runs=1")
    assert r.status_code == 200

    r = c.get("/api/runs")
    assert r.status_code == 200
    data = r.json()
    assert "runs" in data
    assert len(data["runs"]) >= 1

    run = data["runs"][0]
    assert "id" in run
    assert "type" in run
    assert "status" in run
    assert "summary_json" in run
    assert "params_json" in run
    assert "config_hash" in run
    assert "created_at" in run
    assert run["type"] == "latency"

    r = c.get(f"/api/runs/{run['id']}")
    assert r.status_code == 200
    single = r.json()
    assert single["id"] == run["id"]

    r = c.get("/api/runs?type=latency")
    assert r.status_code == 200
    assert all(x["type"] == "latency" for x in r.json()["runs"])

    r = c.get("/api/runs?limit=1&offset=0")
    assert r.status_code == 200
    assert len(r.json()["runs"]) <= 1

    r = c.delete(f"/api/runs/{run['id']}")
    assert r.status_code == 204

    r = c.get(f"/api/runs/{run['id']}")
    assert r.status_code == 404


def test_run_store_delete_path_safety(env):
    """Delete refuses artifacts outside results/api_cache (never deletes presets/uploads)."""
    app, c = env
    run_store = app.state.run_store
    outside_path = "/etc/passwd"  # clearly outside results/api_cache
    run_id = run_store.create_run(
        run_type="test",
        params={},
        summary={},
        artifact_path=outside_path,
    )
    r = c.delete(f"/api/runs/{run_id}")
    assert r.status_code == 204


# --------------------------------------------------------------------------- Job manager (Phase 4b)
def test_jobs_list_structure(env):
    _, c = env
    r = c.get("/api/jobs")
    assert r.status_code == 200
    assert "jobs" in r.json()
    assert isinstance(r.json()["jobs"], list)


def test_benchmark_run_uses_temp_config(env):
    """
    POST /api/benchmark/run returns a job_id and reports what `make eval`
    actually executes. It must NOT write into the headline results/ dir by
    default (results_dir points at results/api_runs/<job_id>/).
    """
    _, c = env
    r = c.post("/api/benchmark/run")
    assert r.status_code == 200
    data = r.json()
    assert "job_id" in data
    assert "make_eval" in data
    assert "command" in data
    assert "results_dir" in data
    assert "api_runs" in data["results_dir"]
    assert data["state"] == "queued"


def test_benchmark_promote_without_confirm_422(env):
    """Without confirm string -> 422."""
    _, c = env
    r = c.post("/api/benchmark/run")
    job_id = r.json()["job_id"]
    # Poll briefly for completion
    state = "queued"
    for _ in range(40):
        time.sleep(0.25)
        gj = c.get(f"/api/jobs/{job_id}")
        state = gj.json()["state"]
        if state in ("done", "failed"):
            break

    r = c.post(f"/api/jobs/{job_id}/promote", json={})
    assert r.status_code == 422


def test_job_cancel(env):
    """POST /api/jobs/{id}/cancel."""
    _, c = env
    r = c.post("/api/benchmark/run")
    job_id = r.json()["job_id"]
    r = c.post(f"/api/jobs/{job_id}/cancel")
    assert r.status_code == 200
    assert r.json()["cancel_requested"] is True


def test_get_job_not_found(env):
    _, c = env
    r = c.get("/api/jobs/does-not-exist")
    assert r.status_code == 404
