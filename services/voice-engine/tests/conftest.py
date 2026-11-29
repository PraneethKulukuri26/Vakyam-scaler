"""Shared pytest fixtures for Scalar Voice Engine tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from voice_engine.core.config import Settings
from voice_engine.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings independent of host .env files."""
    return Settings(
        _env_file=None,
        app_name="Scalar Voice Engine Test",
        app_env="test",
        app_version="0.1.0",
        log_level="WARNING",
        api_v1_prefix="/api/v1",
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired with test settings."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
