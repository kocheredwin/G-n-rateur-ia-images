import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_K2_ENGINE", "mock")
    monkeypatch.setenv("STUDIO_K2_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("STUDIO_K2_FAST", "1")
    from fastapi.testclient import TestClient

    from studio_k2.app import create_app
    from studio_k2.config import Config

    return TestClient(create_app(Config(path=tmp_path / "config.json")))
