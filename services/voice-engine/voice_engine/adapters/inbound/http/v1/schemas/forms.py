"""HTTP schemas for form templates and voice-filled form submissions."""

from typing import Any

from pydantic import BaseModel, Field

from voice_engine.application.forms.ports import FillRunRecord, StoredSubmission, StoredTemplate
from voice_engine.application.forms.service import FormView
from voice_engine.domain.forms.template import FormField, FormGroup, FormTemplate, label_for


def _field_public(fdef: FormField) -> dict[str, Any]:
    return {
        "key": fdef.key,
        "type": fdef.type.value,
        "labels": fdef.labels,
        "required": fdef.required,
        "min": fdef.min,
        "max": fdef.max,
        "unit": fdef.unit,
        "sensitive": fdef.sensitive,
        "visible_if": (
            {"field": fdef.visible_if.field, "in": list(fdef.visible_if.values)}
            if fdef.visible_if
            else None
        ),
        "options": [{"code": o.code, "labels": o.labels} for o in fdef.options],
    }


def _group_public(group: FormGroup) -> dict[str, Any]:
    return {
        "key": group.key,
        "labels": group.labels,
        "repeat": group.repeat,
        "min_items": group.min_items,
        "max_items": group.max_items,
        "item_labels": group.item_labels,
        "summary_fields": list(group.summary_fields),
        "visible_if": (
            {"field": group.visible_if.field, "in": list(group.visible_if.values)}
            if group.visible_if
            else None
        ),
        "fields": [_field_public(f) for f in group.fields],
        "groups": [_group_public(g) for g in group.groups],
    }


def template_public(template: FormTemplate, language: str | None = None) -> dict[str, Any]:
    return {
        "key": template.key,
        "version": template.version,
        "icon": template.icon,
        "title": label_for(template.titles, language),
        "description": label_for(template.descriptions, language),
        "titles": template.titles,
        "descriptions": template.descriptions,
        "sections": [_group_public(s) for s in template.sections],
    }


class PublicFormSubmission(BaseModel):
    submission_id: str
    workspace_id: str
    template_key: str
    template_version: int
    template_title: str | None = None
    template_icon: str | None = None
    title: str
    status: str
    revision: int
    completion_pct: int
    issue_count: int
    created_at: str
    updated_at: str
    submitted_at: str | None

    @classmethod
    def from_stored(
        cls,
        sub: StoredSubmission,
        template: FormTemplate | None = None,
        language: str | None = None,
    ) -> "PublicFormSubmission":
        return cls(
            submission_id=sub.id,
            workspace_id=sub.workspace_id,
            template_key=sub.template_key,
            template_version=sub.template_version,
            template_title=label_for(template.titles, language) if template else None,
            template_icon=template.icon if template else None,
            title=sub.title,
            status=sub.status,
            revision=sub.revision,
            completion_pct=sub.completion_pct,
            issue_count=sub.issue_count,
            created_at=sub.created_at,
            updated_at=sub.updated_at,
            submitted_at=sub.submitted_at,
        )


class PublicIssue(BaseModel):
    id: str
    kind: str
    level: str
    message: str
    path: str | None = None


class PublicQuestionOption(BaseModel):
    value: str
    label: str


class PublicQuestion(BaseModel):
    issue_id: str
    kind: str
    prompt: str
    path: str | None = None
    field_type: str | None = None
    options: list[PublicQuestionOption] = Field(default_factory=list)


class PublicCompletion(BaseModel):
    answered: int
    required: int
    percent: int


class PublicFillRun(BaseModel):
    run_id: str
    status: str
    input_kind: str
    transcript: str
    summary: str
    rejected: list[str]
    error_code: str | None = None
    error_message: str | None = None
    revision_after: int | None = None
    created_at: str

    @classmethod
    def from_record(cls, run: FillRunRecord) -> "PublicFillRun":
        return cls(
            run_id=run.id,
            status=run.status,
            input_kind=run.input_kind,
            transcript=run.transcript,
            summary=run.summary,
            rejected=[str(r.get("reason", "")) for r in run.rejected][:10],
            error_code=run.error_code,
            error_message=run.error_message,
            revision_after=run.revision_after,
            created_at=run.created_at,
        )


class PublicAIQuestion(BaseModel):
    prompt: str
    options: list[str] = Field(default_factory=list)
    paths: list[str] = Field(default_factory=list)


class FormViewResponse(BaseModel):
    success: bool = True
    submission: PublicFormSubmission
    template: dict[str, Any]
    data: dict[str, Any]
    issues: list[PublicIssue]
    questions: list[PublicQuestion]
    completion: PublicCompletion
    last_run: PublicFillRun | None = None
    ai_questions: list[PublicAIQuestion] = Field(default_factory=list)

    @classmethod
    def from_view(cls, view: FormView) -> "FormViewResponse":
        return cls(
            submission=PublicFormSubmission.from_stored(
                view.submission, view.template, view.language
            ),
            template=template_public(view.template, view.language),
            data=view.submission.data,
            issues=[
                PublicIssue(
                    id=i.id, kind=i.kind.value, level=i.level, message=i.message, path=i.path
                )
                for i in view.issues
            ],
            questions=[
                PublicQuestion(
                    issue_id=q.issue_id,
                    kind=q.kind.value,
                    prompt=q.prompt,
                    path=q.path,
                    field_type=q.field_type,
                    options=[PublicQuestionOption(value=o.value, label=o.label) for o in q.options],
                )
                for q in view.questions
            ],
            completion=PublicCompletion(
                answered=view.completion.answered,
                required=view.completion.required,
                percent=view.completion.percent,
            ),
            last_run=PublicFillRun.from_record(view.last_run) if view.last_run else None,
            ai_questions=[PublicAIQuestion(**q) for q in view.ai_questions],
        )


class FormTemplatesResponse(BaseModel):
    success: bool = True
    templates: list[dict[str, Any]]


class FormsCollectionResponse(BaseModel):
    success: bool = True
    forms: list[PublicFormSubmission]


class CreateFormRequest(BaseModel):
    template_key: str = Field(..., min_length=1, max_length=80)
    title: str | None = Field(default=None, max_length=120)


class FillFormRequest(BaseModel):
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    recording_id: str | None = Field(default=None, max_length=128)
    transcription_attempt_id: str | None = Field(default=None, max_length=128)
    text: str | None = Field(default=None, max_length=2000)
    answering_issue_id: str | None = Field(default=None, max_length=300)


class EditFormRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    operations: list[dict[str, Any]] = Field(..., min_length=1, max_length=50)


class SkipQuestionRequest(BaseModel):
    issue_id: str = Field(..., min_length=1, max_length=300)


class RevisionRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)


class SubmitFormRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    accept_warnings: bool = False


def stored_template_public(stored: StoredTemplate, language: str | None = None) -> dict[str, Any]:
    """A workspace template: the editable raw definition plus review metadata."""
    titles = stored.definition.get("title") or {}
    return {
        "key": stored.key,
        "version": stored.version,
        "status": stored.status,
        "source": stored.source,
        "source_filename": stored.source_filename,
        "title": label_for(titles, language) if titles else stored.key,
        "definition": stored.definition,
        "notes": list(stored.notes),
        "created_at": stored.created_at,
        "updated_at": stored.updated_at,
        "published_at": stored.published_at,
    }


class StoredTemplateResponse(BaseModel):
    success: bool = True
    template: dict[str, Any]


class WorkspaceTemplatesResponse(BaseModel):
    success: bool = True
    templates: list[dict[str, Any]]
    drafts: list[dict[str, Any]]


class UpdateTemplateRequest(BaseModel):
    definition: dict[str, Any]


class FormLibraryResponse(BaseModel):
    success: bool = True
    builtin: list[dict[str, Any]]
    forms: list[dict[str, Any]]
