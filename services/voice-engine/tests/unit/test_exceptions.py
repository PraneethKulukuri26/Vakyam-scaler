"""Unit tests for exception hierarchy, centralized handlers, and log redaction."""

import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient
from voice_engine.core.exceptions import (
    ApplicationError,
    ConfigurationError,
    InfrastructureError,
    ProviderError,
    ScalarBaseError,
    register_exception_handlers,
)
from voice_engine.core.logging import SensitiveDataFilter


def test_exception_hierarchy_relationships() -> None:
    assert issubclass(ApplicationError, ScalarBaseError)
    assert issubclass(ConfigurationError, ScalarBaseError)
    assert issubclass(InfrastructureError, ScalarBaseError)
    assert issubclass(ProviderError, InfrastructureError)


def test_central_exception_handler_formats_scalar_and_unexpected_errors() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise-app-error")
    async def raise_app_error() -> None:
        raise ApplicationError(
            "Invalid request payload",
            error_code="BAD_INPUT",
            status_code=400,
            details={"field": "audio"},
        )

    @app.get("/raise-unexpected")
    async def raise_unexpected() -> None:
        raise RuntimeError("boom")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        res_app = test_client.get("/raise-app-error")
        assert res_app.status_code == 400
        assert res_app.json() == {
            "success": False,
            "error": {
                "code": "BAD_INPUT",
                "message": "Invalid request payload",
                "details": {"field": "audio"},
            },
        }

        res_unexpected = test_client.get("/raise-unexpected")
        assert res_unexpected.status_code == 500
        assert res_unexpected.json() == {
            "success": False,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected internal error occurred.",
            },
        }


def test_sensitive_data_log_filter_redacts_secrets() -> None:
    log_filter = SensitiveDataFilter()
    record = logging.LogRecord(
        name="voice_engine.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Connecting with api_key=super_secret_123 and token: abc_xyz",
        args=(),
        exc_info=None,
    )
    assert log_filter.filter(record) is True
    assert "super_secret_123" not in record.getMessage()
    assert "abc_xyz" not in record.getMessage()
    assert "[REDACTED]" in record.getMessage()
