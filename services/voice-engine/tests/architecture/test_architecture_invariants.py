"""Automated architectural boundary and circular-import invariant tests."""

import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.architecture

_PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "voice_engine"


def _collect_imports(directory: Path) -> list[tuple[Path, str]]:
    imports: list[tuple[Path, str]] = []
    for py_file in sorted(directory.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append((py_file, alias.name))
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append((py_file, node.module))
    return imports


def test_domain_layer_has_no_framework_or_adapter_dependencies() -> None:
    forbidden = {
        "fastapi",
        "starlette",
        "httpx",
        "mutagen",
        "sarvam",
        "sarvamai",
        "pydantic_settings",
        "evaluation",
    }
    forbidden_prefixes = (
        "voice_engine.adapters",
        "voice_engine.infrastructure",
        "voice_engine.application",
    )
    for py_file, mod in _collect_imports(_PACKAGE_ROOT / "domain"):
        top = mod.split(".", 1)[0]
        assert top not in forbidden, f"{py_file} imports forbidden module {mod}"
        assert not mod.startswith(forbidden_prefixes), f"{py_file} imports outer layer {mod}"


def test_application_layer_has_no_sarvam_httpx_or_web_dependencies() -> None:
    forbidden = {
        "fastapi",
        "starlette",
        "httpx",
        "mutagen",
        "sarvam",
        "sarvamai",
        "google",
        "pydantic_settings",
        "evaluation",
    }
    forbidden_prefixes = (
        "voice_engine.adapters",
        "voice_engine.infrastructure",
    )
    for py_file, mod in _collect_imports(_PACKAGE_ROOT / "application"):
        top = mod.split(".", 1)[0]
        assert top not in forbidden, f"{py_file} imports forbidden module {mod}"
        assert not mod.startswith(forbidden_prefixes), f"{py_file} imports outer layer {mod}"


def test_gemini_adapter_selection_centralized_in_core_dependencies() -> None:
    for py_file in sorted(_PACKAGE_ROOT.rglob("*.py")):
        rel = py_file.relative_to(_PACKAGE_ROOT).as_posix()
        if rel in {"core/dependencies.py"} or rel.startswith("adapters/outbound/llm/gemini/"):
            continue
        source = py_file.read_text(encoding="utf-8")
        assert (
            "GeminiStructuredLLMClient(" not in source
        ), f"Unexpected GeminiStructuredLLMClient instantiation in {rel}"
        assert "genai.Client(" not in source, f"Unexpected genai.Client instantiation in {rel}"


def test_inbound_http_adapters_do_not_import_outbound_providers_or_httpx() -> None:
    for py_file, mod in _collect_imports(_PACKAGE_ROOT / "adapters" / "inbound"):
        assert not mod.startswith(
            "voice_engine.adapters.outbound"
        ), f"Inbound adapter {py_file} leaks outbound adapter import {mod}"
        assert mod.split(".", 1)[0] not in {
            "httpx",
            "sarvamai",
        }, f"Inbound adapter {py_file} imports HTTP/vendor dependency {mod}"


def test_public_http_schemas_never_expose_storage_paths_or_vendor_types() -> None:
    schema_dir = _PACKAGE_ROOT / "adapters" / "inbound" / "http" / "v1" / "schemas"
    for py_file in sorted(schema_dir.rglob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                assert node.target.id not in {
                    "file_reference",
                    "storage_id",
                    "location",
                    "storage_key",
                    "storage_path",
                }
                ann_src = ast.get_source_segment(source, node.annotation) or ""
                assert "sarvam" not in ann_src.lower()
        for _, mod in _collect_imports(schema_dir):
            assert not mod.startswith("voice_engine.adapters.outbound")
            assert "sarvam" not in mod.lower()


def test_provider_selection_centralized_in_core_dependencies() -> None:
    for py_file in sorted(_PACKAGE_ROOT.rglob("*.py")):
        rel = py_file.relative_to(_PACKAGE_ROOT).as_posix()
        if rel in {"core/dependencies.py"} or rel.startswith("adapters/outbound/stt/sarvam/"):
            continue
        source = py_file.read_text(encoding="utf-8")
        assert "SarvamProvider(" not in source, f"Unexpected SarvamProvider instantiation in {rel}"
        assert "SarvamClient(" not in source, f"Unexpected SarvamClient instantiation in {rel}"


def test_outbound_adapters_do_not_own_or_delete_temporary_audio() -> None:
    outbound_dir = _PACKAGE_ROOT / "adapters" / "outbound"
    for py_file in sorted(outbound_dir.rglob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        assert "AudioTemporaryStorage" not in source
        assert "LocalTemporaryAudioStorage" not in source
        assert ".delete(" not in source
        assert ".unlink(" not in source


def test_no_circular_imports_across_voice_engine_modules() -> None:
    modules = []
    for py_file in sorted(_PACKAGE_ROOT.rglob("*.py")):
        rel = py_file.relative_to(_PACKAGE_ROOT.parent).with_suffix("")
        mod_name = ".".join(rel.parts)
        if mod_name.endswith(".__init__"):
            mod_name = mod_name[: -len(".__init__")]
        modules.append(mod_name)

    script = (
        "import importlib\n"
        f"mods = {modules!r}\n"
        "for m in mods:\n"
        "    importlib.import_module(m)\n"
        "for m in reversed(mods):\n"
        "    importlib.import_module(m)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Import graph failure:\n{proc.stderr}"
    assert importlib.import_module("voice_engine.main").app is not None


def test_use_cases_layer_preserves_hexagonal_boundaries() -> None:
    forbidden = {
        "fastapi",
        "starlette",
        "httpx",
        "sqlite3",
        "mutagen",
        "sarvam",
        "sarvamai",
        "google",
        "pydantic_settings",
        "evaluation",
    }
    forbidden_prefixes = (
        "voice_engine.adapters",
        "voice_engine.infrastructure",
        "voice_engine.application.audio",
        "voice_engine.application.auth",
        "voice_engine.application.lists",
    )
    use_cases_dir = _PACKAGE_ROOT / "use_cases"
    assert use_cases_dir.is_dir()
    for py_file, mod in _collect_imports(use_cases_dir):
        top = mod.split(".", 1)[0]
        assert top not in forbidden, f"{py_file} imports forbidden module {mod}"
        assert not mod.startswith(forbidden_prefixes), f"{py_file} violates layer boundary {mod}"
        if py_file.name != "llm_ports.py":
            assert ".generate_structured(" not in py_file.read_text(
                encoding="utf-8"
            ), f"{py_file} bypasses LLMIntegrationServicePort by calling generate_structured()"


def test_domain_lists_has_no_sqlite_or_use_case_imports() -> None:
    domain_lists_dir = _PACKAGE_ROOT / "domain" / "lists"
    assert domain_lists_dir.is_dir()
    for py_file, mod in _collect_imports(domain_lists_dir):
        assert mod.split(".", 1)[0] != "sqlite3", f"{py_file} imports sqlite3 directly"
        assert not mod.startswith("voice_engine.use_cases"), f"{py_file} leaks use_cases import"


def test_domain_recordings_has_no_sqlite_or_infrastructure_imports() -> None:
    domain_rec_dir = _PACKAGE_ROOT / "domain" / "recordings"
    assert domain_rec_dir.is_dir()
    for py_file, mod in _collect_imports(domain_rec_dir):
        assert mod.split(".", 1)[0] != "sqlite3", f"{py_file} imports sqlite3 directly"
        assert not mod.startswith("voice_engine.infrastructure")
        assert not mod.startswith("voice_engine.application")
        assert not mod.startswith("voice_engine.adapters")


def test_application_recordings_has_no_sqlite_or_web_imports() -> None:
    app_rec_dir = _PACKAGE_ROOT / "application" / "recordings"
    assert app_rec_dir.is_dir()
    for _py_file, mod in _collect_imports(app_rec_dir):
        assert mod.split(".", 1)[0] not in {"sqlite3", "fastapi", "starlette", "httpx", "mutagen"}
        assert not mod.startswith("voice_engine.infrastructure")
        assert not mod.startswith("voice_engine.adapters")


def test_domain_processing_is_pure_without_core_errors_sqlite_or_use_cases() -> None:
    domain_proc_dir = _PACKAGE_ROOT / "domain" / "processing"
    assert domain_proc_dir.is_dir()
    for py_file, mod in _collect_imports(domain_proc_dir):
        assert mod.split(".", 1)[0] != "sqlite3", f"{py_file} imports sqlite3 directly"
        assert not mod.startswith("voice_engine.core"), f"{py_file} leaks core import {mod}"
        assert not mod.startswith("voice_engine.use_cases"), f"{py_file} leaks use_cases import"
        assert not mod.startswith("voice_engine.application")
        assert not mod.startswith("voice_engine.infrastructure")
        assert not mod.startswith("voice_engine.adapters")
