"""
Test configuration. Sets DATA_DIR to a temp dir so tests don't touch real data.
"""
import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture(autouse=True, scope="session")
def tmp_data_dir(tmp_path_factory):
    """Point DATA_DIR at a temp directory for all tests."""
    d = tmp_path_factory.mktemp("data")
    os.environ["DATA_DIR"] = str(d)
    # Reload config to pick up new DATA_DIR
    import importlib
    import app.config
    importlib.reload(app.config)
    return d


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"
