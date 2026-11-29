"""Authenticated HTTP v1 endpoints for voice-filled forms."""

import asyncio
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status

from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.adapters.inbound.http.v1.schemas.forms import (
    CreateFormRequest,
    EditFormRequest,
    FillFormRequest,
    FormLibraryResponse,
    FormsCollectionResponse,
    FormTemplatesResponse,
    FormViewResponse,
    PublicFormSubmission,
    RevisionRequest,
    SkipQuestionRequest,
    StoredTemplateResponse,
    SubmitFormRequest,
    UpdateTemplateRequest,
    WorkspaceTemplatesResponse,
    stored_template_public,
    template_public,
)
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.core.dependencies import (
    FormServiceDep,
    SettingsDep,
    TemplateImportServiceDep,
    TranscriptionServiceDep,
)
from voice_engine.core.errors import ApplicationError, RequestTimeoutError
from voice_engine.domain.transcription.schemas import TranscriptionMode

forms_router = APIRouter(tags=["Forms"])

_ERRORS = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


def _language(user: object) -> str | None:
    dictionary = getattr(user, "dictionary", None)
    return dictionary.primary_language if dictionary else None


@forms_router.get(
    "/form-templates",
    response_model=FormTemplatesResponse,
    responses=_ERRORS,
    summary="List form templates that can be filled by voice",
)
async def list_form_templates(
    current_user: CurrentUserDep, forms: FormServiceDep
) -> FormTemplatesResponse:
    language = _language(current_user)
    return FormTemplatesResponse(
        templates=[template_public(t, language) for t, _ in forms.list_templates()]
    )


@forms_router.get(
    "/workspaces/{workspace_id}/form-templates",
    response_model=WorkspaceTemplatesResponse,
    responses=_ERRORS,
    summary="Built-in forms, this workspace's published forms, and drafts waiting for review",
)
async def list_workspace_form_templates(
    workspace_id: str,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
    imports: TemplateImportServiceDep,
) -> WorkspaceTemplatesResponse:
    language = _language(current_user)
    templates = []
    for template, stored in forms.list_templates(user=current_user, workspace_id=workspace_id):
        entry = template_public(template, language)
        entry["custom"] = stored is not None
        entry["source"] = stored.source if stored else "builtin"
        templates.append(entry)
    drafts = [stored_template_public(d, language) for d in imports.list_drafts(user=current_user)]
    return WorkspaceTemplatesResponse(templates=templates, drafts=drafts)


_UPLOAD_ERRORS = {**_ERRORS, 503: {"model": ErrorResponse}}


async def _read_upload(file: UploadFile) -> bytes:
    # Read one byte past the limit so oversize files are rejected without loading everything.
    from voice_engine.application.forms.templates import MAX_IMPORT_BYTES

    return await file.read(MAX_IMPORT_BYTES + 1)


@forms_router.post(
    "/workspaces/{workspace_id}/form-templates/from-document",
    response_model=StoredTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_UPLOAD_ERRORS,
    summary="Read a photo or PDF of a paper form into a draft form for review",
)
async def import_form_from_document(
    workspace_id: str,
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
    file: Annotated[UploadFile, File(description="Photo (JPG/PNG/WEBP) or PDF of the form.")],
) -> StoredTemplateResponse:
    stored = await imports.import_document(
        user=current_user,
        workspace_id=workspace_id,
        filename=file.filename,
        data=await _read_upload(file),
    )
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.post(
    "/workspaces/{workspace_id}/form-templates/from-xlsform",
    response_model=StoredTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Import an XLSForm (ODK, KoboToolbox, SurveyCTO) as a draft form for review",
)
async def import_form_from_xlsform(
    workspace_id: str,
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
    file: Annotated[UploadFile, File(description="XLSForm .xlsx file.")],
) -> StoredTemplateResponse:
    stored = imports.import_xlsform(
        user=current_user,
        workspace_id=workspace_id,
        filename=file.filename,
        data=await _read_upload(file),
    )
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.get(
    "/form-templates/{template_key}",
    response_model=StoredTemplateResponse,
    responses=_ERRORS,
    summary="Get one of your imported forms (draft or published)",
)
async def get_stored_form_template(
    template_key: str, current_user: CurrentUserDep, imports: TemplateImportServiceDep
) -> StoredTemplateResponse:
    stored = imports.get(user=current_user, key=template_key)
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.put(
    "/form-templates/{template_key}",
    response_model=StoredTemplateResponse,
    responses=_ERRORS,
    summary="Save reviewer edits to a draft form",
)
async def update_stored_form_template(
    template_key: str,
    payload: UpdateTemplateRequest,
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
) -> StoredTemplateResponse:
    stored = imports.update_draft(
        user=current_user, key=template_key, definition=payload.definition
    )
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.post(
    "/form-templates/{template_key}/publish",
    response_model=StoredTemplateResponse,
    responses=_ERRORS,
    summary="Publish a reviewed draft so it can be filled by voice",
)
async def publish_stored_form_template(
    template_key: str, current_user: CurrentUserDep, imports: TemplateImportServiceDep
) -> StoredTemplateResponse:
    stored = imports.publish(user=current_user, key=template_key)
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.delete(
    "/form-templates/{template_key}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Delete an imported form that has no filled copies",
)
async def delete_stored_form_template(
    template_key: str, current_user: CurrentUserDep, imports: TemplateImportServiceDep
) -> Response:
    imports.delete(user=current_user, key=template_key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@forms_router.get(
    "/workspaces/{workspace_id}/form-submissions",
    response_model=FormsCollectionResponse,
    responses=_ERRORS,
    summary="List forms in a workspace",
)
async def list_form_submissions(
    workspace_id: str, current_user: CurrentUserDep, forms: FormServiceDep
) -> FormsCollectionResponse:
    language = _language(current_user)
    rows = forms.list_submissions(user=current_user, workspace_id=workspace_id)
    return FormsCollectionResponse(
        forms=[PublicFormSubmission.from_stored(sub, template, language) for sub, template in rows]
    )


@forms_router.post(
    "/workspaces/{workspace_id}/form-submissions",
    response_model=FormViewResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Start a form from a template",
)
async def create_form_submission(
    workspace_id: str,
    payload: CreateFormRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    view = forms.create_submission(
        user=current_user,
        workspace_id=workspace_id,
        template_key=payload.template_key,
        title=payload.title,
    )
    return FormViewResponse.from_view(view)


@forms_router.get(
    "/form-submissions/{submission_id}",
    response_model=FormViewResponse,
    responses=_ERRORS,
    summary="Get a form with its values, problems, and next questions",
)
async def get_form_submission(
    submission_id: str, current_user: CurrentUserDep, forms: FormServiceDep
) -> FormViewResponse:
    return FormViewResponse.from_view(
        forms.get_view(user=current_user, submission_id=submission_id)
    )


@forms_router.post(
    "/form-submissions/{submission_id}/fill",
    response_model=FormViewResponse,
    responses={**_ERRORS, 503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}},
    summary="Fill the form from a recording or a typed answer",
)
async def fill_form_submission(
    submission_id: str,
    payload: FillFormRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    view = await forms.fill(
        user=current_user,
        submission_id=submission_id,
        idempotency_key=payload.idempotency_key,
        recording_id=payload.recording_id,
        transcription_attempt_id=payload.transcription_attempt_id,
        text=payload.text,
        answering_issue_id=payload.answering_issue_id,
    )
    return FormViewResponse.from_view(view)


@forms_router.post(
    "/form-submissions/{submission_id}/edits",
    response_model=FormViewResponse,
    responses=_ERRORS,
    summary="Apply manual edits (typed values, add/remove items)",
)
async def edit_form_submission(
    submission_id: str,
    payload: EditFormRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    view = forms.edit(
        user=current_user,
        submission_id=submission_id,
        expected_revision=payload.expected_revision,
        operations=payload.operations,
    )
    return FormViewResponse.from_view(view)


@forms_router.post(
    "/form-submissions/{submission_id}/skip",
    response_model=FormViewResponse,
    responses=_ERRORS,
    summary="Stop asking a question",
)
async def skip_form_question(
    submission_id: str,
    payload: SkipQuestionRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    return FormViewResponse.from_view(
        forms.skip(user=current_user, submission_id=submission_id, issue_id=payload.issue_id)
    )


@forms_router.post(
    "/form-submissions/{submission_id}/undo",
    response_model=FormViewResponse,
    responses=_ERRORS,
    summary="Undo the last change",
)
async def undo_form_change(
    submission_id: str,
    payload: RevisionRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    return FormViewResponse.from_view(
        forms.undo(
            user=current_user,
            submission_id=submission_id,
            expected_revision=payload.expected_revision,
        )
    )


@forms_router.post(
    "/form-submissions/{submission_id}/submit",
    response_model=FormViewResponse,
    responses=_ERRORS,
    summary="Submit the form (blocked while it has errors)",
)
async def submit_form_submission(
    submission_id: str,
    payload: SubmitFormRequest,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
) -> FormViewResponse:
    view = forms.submit(
        user=current_user,
        submission_id=submission_id,
        expected_revision=payload.expected_revision,
        accept_warnings=payload.accept_warnings,
    )
    return FormViewResponse.from_view(view)


@forms_router.delete(
    "/form-submissions/{submission_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Delete a form and its recordings",
)
async def delete_form_submission(
    submission_id: str, current_user: CurrentUserDep, forms: FormServiceDep
) -> None:
    await forms.delete(user=current_user, submission_id=submission_id)


@forms_router.get(
    "/form-submissions/{submission_id}/export",
    responses=_ERRORS,
    summary="Export a form as CSV (with codes) or JSON",
)
async def export_form_submission(
    submission_id: str,
    current_user: CurrentUserDep,
    forms: FormServiceDep,
    format: Annotated[str, Query(pattern="^(csv|json)$")] = "csv",
) -> Response:
    content, filename, media_type = forms.export(
        user=current_user, submission_id=submission_id, fmt=format
    )
    return Response(
        content=content.encode("utf-8"),
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"form.{format}\"; filename*=UTF-8''{quote(filename)}"
            )
        },
    )


# ---------------------------------------------------------------------------- form library
# Forms are kept in a personal library: made once (photo/PDF, XLSForm, or by voice) and usable
# in every workspace.


@forms_router.get(
    "/form-library",
    response_model=FormLibraryResponse,
    responses=_ERRORS,
    summary="Your form library: built-in forms plus every form you made (drafts and published)",
)
async def get_form_library(
    current_user: CurrentUserDep, forms: FormServiceDep, imports: TemplateImportServiceDep
) -> FormLibraryResponse:
    language = _language(current_user)
    stored, counts = imports.library(user=current_user)
    builtin = []
    for template, _ in forms.list_templates():
        entry = template_public(template, language)
        entry["filled_count"] = counts.get(template.key, 0)
        builtin.append(entry)
    mine = []
    for item in stored:
        entry = stored_template_public(item, language)
        entry["filled_count"] = counts.get(item.key, 0)
        mine.append(entry)
    return FormLibraryResponse(builtin=builtin, forms=mine)


@forms_router.post(
    "/form-library/from-document",
    response_model=StoredTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_UPLOAD_ERRORS,
    summary="Add a form to your library from a photo or PDF of a paper form",
)
async def library_import_document(
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
    file: Annotated[UploadFile, File(description="Photo (JPG/PNG/WEBP) or PDF of the form.")],
) -> StoredTemplateResponse:
    stored = await imports.import_document(
        user=current_user, workspace_id=None, filename=file.filename, data=await _read_upload(file)
    )
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.post(
    "/form-library/from-xlsform",
    response_model=StoredTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Add a form to your library from an XLSForm (ODK, KoboToolbox, SurveyCTO)",
)
async def library_import_xlsform(
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
    file: Annotated[UploadFile, File(description="XLSForm .xlsx file.")],
) -> StoredTemplateResponse:
    stored = imports.import_xlsform(
        user=current_user, workspace_id=None, filename=file.filename, data=await _read_upload(file)
    )
    return StoredTemplateResponse(template=stored_template_public(stored, _language(current_user)))


@forms_router.post(
    "/form-library/from-voice",
    response_model=StoredTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_UPLOAD_ERRORS,
    summary="Design a new form by describing it (a voice recording or typed text)",
)
async def library_design_from_voice(
    current_user: CurrentUserDep,
    imports: TemplateImportServiceDep,
    transcription: TranscriptionServiceDep,
    settings: SettingsDep,
    file: Annotated[
        UploadFile | None, File(description="Recording of the person describing the form.")
    ] = None,
    text: Annotated[str | None, Form(description="Typed description, used when no audio.")] = None,
) -> StoredTemplateResponse:
    description = (text or "").strip()
    if file is not None:
        request = TranscriptionRequest(
            audio=IncomingAudioDTO(
                stream=file.file,
                original_filename=file.filename or "form_description.wav",
                declared_mime_type=file.content_type,
                declared_size_bytes=file.size,
            ),
            language=None,
            auto_detect_language=True,
            mode=TranscriptionMode.CODEMIX,
        )
        try:
            result = await asyncio.wait_for(
                transcription.transcribe(request), timeout=settings.http_request_timeout_seconds
            )
        except TimeoutError as exc:
            raise RequestTimeoutError() from exc
        description = result.transcript.strip()
    if not description:
        raise ApplicationError(
            "We could not hear anything. Please say which questions the form should have.",
            error_code="FORM_DESIGN_TOO_SHORT",
            status_code=422,
        )
    stored = await imports.design_from_description(user=current_user, description=description)
    body = stored_template_public(stored, _language(current_user))
    body["transcript"] = description
    return StoredTemplateResponse(template=body)
