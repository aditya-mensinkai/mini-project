"""
Test fixtures for FastAPI backend.
"""

import pytest
from fastapi.testclient import TestClient
from pathlib import Path
import tempfile
import shutil

from api.main import create_app
from api.utils.rate_limit import reset_all


@pytest.fixture
def temp_config_dir():
    """Create a temporary directory with test config."""
    tmpdir = tempfile.mkdtemp()
    yield tmpdir
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    """Reset rate limiters before each test to avoid cross-test interference."""
    reset_all()


@pytest.fixture
def test_client():
    """Create a FastAPI test client with lifespan context."""
    app = create_app()
    # TestClient context manager ensures lifespan events (startup/shutdown) are triggered
    with TestClient(app) as client:
        yield client
