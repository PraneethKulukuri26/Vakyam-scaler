"""Template import flows: photo/PDF (fake vision reader) and XLSForm, review, publish, fill."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from voice_engine.application.forms.ports import ExtractedForm
from voice_engine.core.config import Settings
from voice_engine.main import create_app
from voice_engine.use_cases.fill_form.document_reader import to_template_dict

pytestmark = pytest.mark.integration

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200
PDF = b"%PDF-1.4\n" + b"0" * 200


class _FakeReader:
    def __init__(self, raw: dict) -> None:
        self.raw = raw
        self.calls: list[str] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def read(self, *, data: bytes, mime_type: str, language: str | None) -> ExtractedForm:
        self.calls.append(mime_type)
        definition, reason, notes = to_template_dict(self.raw)
        return ExtractedForm(definition=definition, not_a_form_reason=reason, notes=tuple(notes))


PAPER_FORM = {
    "is_form": True,
    "form_language": "te",
    "title_en": "Pension application",
    "title_local": "పింఛను దరఖాస్తు",
    "sections": [
        {
            "key": "applicant",
            "title_en": "Applicant",
            "title_local": "దరఖాస్తుదారు",
            "repeat": False,
            "fields": [
                {
                    "key": "name",
                    "label_en": "Name",
                    "label_local": "పేరు",
                    "type": "text",
                    "required": True,
                },
                {
                    "key": "age",
                    "label_en": "Age",
                    "label_local": "వయస్సు",
                    "type": "integer",
                    "min": 0,
                    "max": 120,
                },
                {"key": "aadhaar_no", "label_en": "Aadhaar number", "type": "text"},
                {
                    "key": "sex",
                    "label_en": "Sex",
                    "type": "select",
                    "options": [
                        {"code": "M", "label_en": "Male", "label_local": "పురుషుడు"},
                        {"code": "F", "label_en": "Female", "label_local": "స్త్రీ"},
                    ],
                },
                {
                    "key": "widow",
                    "label_en": "Widow?",
                    "type": "select",
                    "options": [
                        {"code": "YES", "label_en": "Yes"},
                        {"code": "NO", "label_en": "No"},
                    ],
                },
            ],
        },
        {
            "key": "family",
            "title_en": "Family members",
            "repeat": True,
            "item_label_en": "Member",
            "fields": [
                {"key": "member_name", "label_en": "Name", "type": "text"},
                {
                    "key": "relation",
                    "label_en": "Relation",
                    "type": "select",
                    "options": [{"code": "SON", "label_en": "Son"}],
                },
            ],
        },
    ],
    "notes": ["Skipped the office-use box."],
}


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        gemini_api_key=None,
        audio_temp_directory=tmp_path / "audio_tmp",
        recording_storage_directory=tmp_path / "recordings",
        sqlite_db_path=tmp_path / "forms.db",
        rate_limit_enabled=False,
    )


def _register(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register", json={"identifier": email, "password": "StrongPassword!123"}
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ws = client.post("/api/v1/auth/workspaces", headers=headers, json={"name": "Team"})
    return headers, ws.json()["workspace"]["id"]


def _xlsform() -> bytes:
    wb = Workbook()
    survey = wb.active
    survey.title = "survey"
    survey.append(
        [
            "type",
            "name",
            "label::English (en)",
            "label::Telugu (te)",
            "required",
            "relevant",
            "constraint",
        ]
    )
    survey.append(["start", "start", "", "", "", "", ""])
    survey.append(["text", "village", "Village", "గ్రామం", "yes", "", ""])
    survey.append(["select_one yes_no", "has_toilet", "Has toilet?", "", "", "", ""])
    survey.append(["select_one water", "water_source", "Water source", "", "", "", ""])
    survey.append(["text", "other_water", "Other source", "", "", "${water_source} = 'other'", ""])
    survey.append(["note", "intro", "Thank you", "", "", "", ""])
    survey.append(["begin_repeat", "members", "Members", "సభ్యులు", "", "", ""])
    survey.append(["text", "m_name", "Name", "పేరు", "", "", ""])
    survey.append(["integer", "m_age", "Age", "", "", "", ". >= 0 and . <= 110"])
    survey.append(["geopoint", "home_gps", "GPS", "", "", "", ""])
    survey.append(["end_repeat", "", "", "", "", "", ""])
    choices = wb.create_sheet("choices")
    choices.append(["list_name", "name", "label::English (en)"])
    choices.append(["water", "tap", "Tap"])
    choices.append(["water", "well", "Well"])
    choices.append(["water", "other", "Other"])
    settings = wb.create_sheet("settings")
    settings.append(["form_title", "form_id"])
    settings.append(["Village WASH survey", "wash"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_photo_import_review_publish_and_fill(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        reader = _FakeReader(PAPER_FORM)
        app.state.template_import_service._reader = reader
        headers, ws = _register(client, "imp@example.com")
        other, other_ws = _register(client, "other@example.com")

        resp = client.post(
            f"/api/v1/workspaces/{ws}/form-templates/from-document",
            headers=headers,
            files={"file": ("pension.jpg", JPEG, "image/jpeg")},
        )
        assert resp.status_code == 201, resp.text
        draft = resp.json()["template"]
        assert reader.calls == ["image/jpeg"]
        assert draft["status"] == "draft" and draft["source"] == "document"
        fields = {f["key"]: f for f in draft["definition"]["sections"][0]["fields"]}
        assert fields["name"]["label"] == {"en": "Name", "te": "పేరు"}
        assert fields["has_aadhaar_no"]["type"] == "boolean"  # ID number never stored
        assert fields["widow"]["type"] == "boolean"  # yes/no select collapsed
        family = draft["definition"]["sections"][1]
        assert family["repeat"]["max"] == 30
        assert family["fields"][1]["type"] == "text"  # single option is not a real choice
        assert any("identity numbers" in n for n in draft["notes"])

        key = draft["key"]
        # Drafts are not offered for filling yet, and not visible to other users.
        listing = client.get(f"/api/v1/workspaces/{ws}/form-templates", headers=headers).json()
        assert key not in {t["key"] for t in listing["templates"]}
        assert [d["key"] for d in listing["drafts"]] == [key]
        assert client.get(f"/api/v1/form-templates/{key}", headers=other).status_code == 404
        assert (
            client.get(f"/api/v1/workspaces/{other_ws}/form-templates", headers=other).json()[
                "drafts"
            ]
            == []
        )
        start = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions", headers=headers, json={"template_key": key}
        )
        assert start.status_code == 404

        # Reviewer removes a field and renames the form.
        definition = draft["definition"]
        definition["sections"][0]["fields"] = [
            f for f in definition["sections"][0]["fields"] if f["key"] != "has_aadhaar_no"
        ]
        definition["title"]["en"] = "Old-age pension"
        saved = client.put(
            f"/api/v1/form-templates/{key}", headers=headers, json={"definition": definition}
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["template"]["title"] in ("Old-age pension", "పింఛను దరఖాస్తు")

        published = client.post(f"/api/v1/form-templates/{key}/publish", headers=headers)
        assert published.json()["template"]["status"] == "published"
        assert (
            client.put(
                f"/api/v1/form-templates/{key}", headers=headers, json={"definition": definition}
            ).status_code
            == 409
        )

        listing = client.get(f"/api/v1/workspaces/{ws}/form-templates", headers=headers).json()
        custom = next(t for t in listing["templates"] if t["key"] == key)
        assert custom["custom"] is True and listing["drafts"] == []

        start = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions", headers=headers, json={"template_key": key}
        )
        assert start.status_code == 201, start.text
        sid = start.json()["submission"]["submission_id"]
        assert client.get(f"/api/v1/form-submissions/{sid}", headers=headers).status_code == 200

        # In use -> cannot delete.
        assert client.delete(f"/api/v1/form-templates/{key}", headers=headers).status_code == 409


def test_document_import_rejects_bad_inputs(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        headers, ws = _register(client, "bad@example.com")
        url = f"/api/v1/workspaces/{ws}/form-templates/from-document"

        # Without a configured AI the reader is unavailable.
        resp = client.post(url, headers=headers, files={"file": ("f.pdf", PDF, "application/pdf")})
        assert resp.status_code == 503

        app.state.template_import_service._reader = _FakeReader(
            {
                "is_form": False,
                "not_a_form_reason": "This is a photo of a cat.",
                "sections": [],
                "notes": [],
            }
        )
        resp = client.post(url, headers=headers, files={"file": ("cat.jpg", JPEG, "image/jpeg")})
        assert resp.status_code == 422 and resp.json()["error"]["code"] == "FORM_IMPORT_NOT_A_FORM"

        resp = client.post(
            url, headers=headers, files={"file": ("x.jpg", b"not an image", "image/jpeg")}
        )
        assert resp.json()["error"]["code"] == "FORM_IMPORT_UNSUPPORTED_FILE"

        resp = client.post(url, headers=headers, files={"file": ("e.jpg", b"", "image/jpeg")})
        assert resp.json()["error"]["code"] == "FORM_IMPORT_EMPTY"

        big = b"\xff\xd8\xff" + b"0" * (10 * 1024 * 1024 + 10)
        resp = client.post(url, headers=headers, files={"file": ("big.jpg", big, "image/jpeg")})
        assert resp.json()["error"]["code"] == "FORM_IMPORT_TOO_LARGE"

        app.state.template_import_service._reader = _FakeReader(
            {
                "is_form": True,
                "sections": [{"key": "a", "title_en": "A", "repeat": False, "fields": []}],
                "notes": [],
            }
        )
        resp = client.post(
            url,
            headers=headers,
            files={"file": ("blank.png", b"\x89PNG\r\n\x1a\n0000", "image/png")},
        )
        assert resp.json()["error"]["code"] == "FORM_IMPORT_NO_FIELDS"

        resp = client.post(
            "/api/v1/workspaces/nope/form-templates/from-document",
            headers=headers,
            files={"file": ("f.jpg", JPEG, "image/jpeg")},
        )
        assert resp.status_code == 404


def test_xlsform_import(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        headers, ws = _register(client, "xls@example.com")
        url = f"/api/v1/workspaces/{ws}/form-templates/from-xlsform"
        resp = client.post(
            url,
            headers=headers,
            files={"file": ("wash.xlsx", _xlsform(), "application/octet-stream")},
        )
        assert resp.status_code == 201, resp.text
        tpl = resp.json()["template"]
        d = tpl["definition"]
        assert d["title"]["en"] == "Village WASH survey"
        details, members = d["sections"]
        fields = {f["key"]: f for f in details["fields"]}
        assert fields["village"]["required"] is True and fields["village"]["label"]["te"] == "గ్రామం"
        assert fields["has_toilet"]["type"] == "boolean"
        assert [o["code"] for o in fields["water_source"]["options"]] == ["TAP", "WELL", "OTHER"]
        assert fields["other_water"]["visible_if"] == {"field": "water_source", "in": ["OTHER"]}
        assert "intro" not in fields and "start" not in fields
        assert members["repeat"] and members["title"]["te"] == "సభ్యులు"
        age = next(f for f in members["fields"] if f["key"] == "m_age")
        assert (age["min"], age["max"]) == (0, 110)
        assert any("geopoint" in n for n in tpl["notes"])

        assert (
            client.post(f"/api/v1/form-templates/{tpl['key']}/publish", headers=headers).status_code
            == 200
        )
        start = client.post(
            f"/api/v1/workspaces/{ws}/form-submissions",
            headers=headers,
            json={"template_key": tpl["key"]},
        )
        assert start.status_code == 201, start.text

        bad = client.post(
            url, headers=headers, files={"file": ("x.xlsx", b"hello", "application/octet-stream")}
        )
        assert bad.json()["error"]["code"] == "FORM_IMPORT_UNSUPPORTED_FILE"
        wb = Workbook()
        wb.active.title = "data"
        buf = io.BytesIO()
        wb.save(buf)
        bad = client.post(
            url,
            headers=headers,
            files={"file": ("x.xlsx", buf.getvalue(), "application/octet-stream")},
        )
        assert bad.json()["error"]["code"] == "FORM_IMPORT_INVALID_XLSFORM"

        # Unused draft can be deleted.
        draft = client.post(
            url,
            headers=headers,
            files={"file": ("w2.xlsx", _xlsform(), "application/octet-stream")},
        )
        key = draft.json()["template"]["key"]
        assert client.delete(f"/api/v1/form-templates/{key}", headers=headers).status_code == 204
        assert client.get(f"/api/v1/form-templates/{key}", headers=headers).status_code == 404


class _FakeDesigner:
    def __init__(self, raw: dict) -> None:
        self.raw = raw
        self.descriptions: list[str] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def design(self, *, description: str, language: str | None) -> ExtractedForm:
        self.descriptions.append(description)
        definition, reason, notes = to_template_dict(self.raw)
        return ExtractedForm(definition=definition, not_a_form_reason=reason, notes=tuple(notes))


VOICE_FORM = {
    "is_form": True,
    "form_language": "te",
    "title_en": "School children",
    "title_local": "బడి పిల్లలు",
    "sections": [
        {
            "key": "family",
            "title_en": "Family",
            "repeat": False,
            "fields": [
                {
                    "key": "father_name",
                    "label_en": "Father's name",
                    "type": "text",
                    "required": True,
                }
            ],
        },
        {
            "key": "children",
            "title_en": "Children",
            "repeat": True,
            "item_label_en": "Child",
            "fields": [
                {"key": "name", "label_en": "Name", "label_local": "పేరు", "type": "text"},
                {"key": "school", "label_en": "School", "type": "text"},
            ],
        },
    ],
    "notes": [],
}


def test_form_library_is_shared_across_workspaces_and_supports_voice_design(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        designer = _FakeDesigner(VOICE_FORM)
        app.state.template_import_service._designer = designer
        headers, ws1 = _register(client, "lib@example.com")
        ws2 = client.post(
            "/api/v1/auth/workspaces", headers=headers, json={"name": "Second"}
        ).json()["workspace"]["id"]
        other, _ = _register(client, "stranger@example.com")

        said = "ఒక ఫారం కావాలి: తండ్రి పేరు తప్పనిసరి, ప్రతి పిల్లవాడి పేరు, ఏ బడి"
        resp = client.post("/api/v1/form-library/from-voice", headers=headers, data={"text": said})
        assert resp.status_code == 201, resp.text
        draft = resp.json()["template"]
        assert draft["source"] == "voice" and draft["status"] == "draft"
        assert draft["transcript"] == said and designer.descriptions == [said]
        assert draft["definition"]["sections"][1]["repeat"]["item_label"]["en"] == "Child"
        assert any("Made from what you said" in n for n in draft["notes"])
        key = draft["key"]

        # Drafts show up in every workspace's chooser for review; published forms in every chooser.
        for ws in (ws1, ws2):
            listing = client.get(f"/api/v1/workspaces/{ws}/form-templates", headers=headers).json()
            assert [d["key"] for d in listing["drafts"]] == [key]
        assert (
            client.post(f"/api/v1/form-templates/{key}/publish", headers=headers).status_code == 200
        )
        for ws in (ws1, ws2):
            listing = client.get(f"/api/v1/workspaces/{ws}/form-templates", headers=headers).json()
            assert key in {t["key"] for t in listing["templates"]}
            started = client.post(
                f"/api/v1/workspaces/{ws}/form-submissions",
                headers=headers,
                json={"template_key": key},
            )
            assert started.status_code == 201, started.text

        library = client.get("/api/v1/form-library", headers=headers).json()
        mine = {f["key"]: f for f in library["forms"]}
        assert mine[key]["filled_count"] == 2
        assert {b["key"] for b in library["builtin"]} == {"household_survey", "tailor_measurement"}
        assert client.get("/api/v1/form-library", headers=other).json()["forms"] == []

        # Library uploads need no workspace.
        xls = client.post(
            "/api/v1/form-library/from-xlsform",
            headers=headers,
            files={"file": ("wash.xlsx", _xlsform(), "application/octet-stream")},
        )
        assert xls.status_code == 201

        # Errors: nothing said, and the AI could not find any questions.
        empty = client.post("/api/v1/form-library/from-voice", headers=headers, data={"text": "  "})
        assert empty.json()["error"]["code"] == "FORM_DESIGN_TOO_SHORT"
        designer.raw = {
            "is_form": False,
            "not_a_form_reason": "Say the questions.",
            "sections": [],
            "notes": [],
        }
        unclear = client.post(
            "/api/v1/form-library/from-voice",
            headers=headers,
            data={"text": "hello hello how are you"},
        )
        assert unclear.json()["error"]["code"] == "FORM_DESIGN_UNCLEAR"
