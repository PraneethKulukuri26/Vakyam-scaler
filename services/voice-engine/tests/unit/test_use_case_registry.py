"""Unit tests for UseCaseRegistry discovery, registration, and resolution."""

import pytest
from voice_engine.core.errors import ApplicationError
from voice_engine.use_cases import UseCaseId, UseCaseRegistry
from voice_engine.use_cases.create_list import CreateListUseCaseHandler

pytestmark = pytest.mark.unit


def test_use_case_registry_registers_lists_and_resolves() -> None:
    registry = UseCaseRegistry()
    handler = CreateListUseCaseHandler()
    registry.register(handler)

    available = registry.list_available()
    assert len(available) == 1
    assert available[0].id == UseCaseId.CREATE_LIST
    assert available[0].name == "Create a List"
    assert available[0].intelligence_ready is False

    assert registry.resolve(UseCaseId.CREATE_LIST) is handler
    assert registry.resolve("CREATE_LIST") is handler


def test_use_case_registry_rejects_duplicate_and_unknown_ids() -> None:
    registry = UseCaseRegistry()
    registry.register(CreateListUseCaseHandler())

    with pytest.raises(ValueError, match="already registered"):
        registry.register(CreateListUseCaseHandler())

    with pytest.raises(ApplicationError) as exc_info:
        registry.resolve("SURVEY_FORM")
    assert exc_info.value.status_code == 404
    assert exc_info.value.error_code == "USE_CASE_NOT_FOUND"
