import { apiBaseUrl, ApiError, requestJson } from "./authApi";
import type {
  FormEditOp,
  FormSubmissionSummary,
  FormTemplateDef,
  FormView,
  RawTemplateDef,
  StoredTemplateInfo,
  WorkspaceTemplateDef,
} from "../types/forms";

const enc = encodeURIComponent;

export async function apiListFormTemplates(token: string): Promise<{ templates: FormTemplateDef[] }> {
  return requestJson("/api/v1/form-templates", { method: "GET", token });
}

export async function apiListForms(
  token: string,
  workspaceId: string,
): Promise<{ forms: FormSubmissionSummary[] }> {
  return requestJson(`/api/v1/workspaces/${enc(workspaceId)}/form-submissions`, { method: "GET", token });
}

export async function apiCreateForm(
  token: string,
  workspaceId: string,
  templateKey: string,
): Promise<FormView> {
  return requestJson(`/api/v1/workspaces/${enc(workspaceId)}/form-submissions`, {
    method: "POST",
    token,
    body: JSON.stringify({ template_key: templateKey }),
  });
}

export async function apiGetForm(token: string, submissionId: string): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}`, { method: "GET", token });
}

export async function apiFillForm(
  token: string,
  submissionId: string,
  payload: {
    idempotency_key: string;
    recording_id?: string | null;
    transcription_attempt_id?: string | null;
    text?: string | null;
    answering_issue_id?: string | null;
  },
): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}/fill`, {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export async function apiEditForm(
  token: string,
  submissionId: string,
  expectedRevision: number,
  operations: FormEditOp[],
): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}/edits`, {
    method: "POST",
    token,
    body: JSON.stringify({ expected_revision: expectedRevision, operations }),
  });
}

export async function apiSkipFormQuestion(
  token: string,
  submissionId: string,
  issueId: string,
): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}/skip`, {
    method: "POST",
    token,
    body: JSON.stringify({ issue_id: issueId }),
  });
}

export async function apiUndoForm(token: string, submissionId: string, expectedRevision: number): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}/undo`, {
    method: "POST",
    token,
    body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export async function apiSubmitForm(
  token: string,
  submissionId: string,
  expectedRevision: number,
  acceptWarnings: boolean,
): Promise<FormView> {
  return requestJson(`/api/v1/form-submissions/${enc(submissionId)}/submit`, {
    method: "POST",
    token,
    body: JSON.stringify({ expected_revision: expectedRevision, accept_warnings: acceptWarnings }),
  });
}

export async function apiDeleteForm(token: string, submissionId: string): Promise<void> {
  await requestJson(`/api/v1/form-submissions/${enc(submissionId)}`, { method: "DELETE", token });
}

export async function apiExportForm(
  token: string,
  submissionId: string,
  format: "csv" | "json",
): Promise<Blob> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/form-submissions/${enc(submissionId)}/export?format=${format}`,
    { method: "GET", headers: { Authorization: `Bearer ${token}` } },
  );
  if (!response.ok) {
    throw new ApiError("Could not export this form right now.", response.status, `HTTP_${response.status}`);
  }
  return response.blob();
}

export async function apiListWorkspaceFormTemplates(
  token: string,
  workspaceId: string,
): Promise<{ templates: WorkspaceTemplateDef[]; drafts: StoredTemplateInfo[] }> {
  return requestJson(`/api/v1/workspaces/${enc(workspaceId)}/form-templates`, { method: "GET", token });
}

export async function apiImportFormTemplate(
  token: string,
  kind: "document" | "xlsform",
  file: File,
): Promise<{ template: StoredTemplateInfo }> {
  const body = new FormData();
  body.append("file", file, file.name);
  const path = kind === "document" ? "from-document" : "from-xlsform";
  return requestJson(`/api/v1/form-library/${path}`, { method: "POST", token, body });
}

/** Design a new form from a spoken description (WAV recording) or typed text. */
export async function apiDesignFormByVoice(
  token: string,
  input: { audio?: Blob; filename?: string; text?: string },
): Promise<{ template: StoredTemplateInfo & { transcript?: string } }> {
  const body = new FormData();
  if (input.audio) body.append("file", input.audio, input.filename ?? "form_description.wav");
  if (input.text) body.append("text", input.text);
  return requestJson("/api/v1/form-library/from-voice", { method: "POST", token, body });
}

export async function apiGetFormLibrary(
  token: string,
): Promise<{ builtin: (FormTemplateDef & { filled_count: number })[]; forms: (StoredTemplateInfo & { filled_count: number })[] }> {
  return requestJson("/api/v1/form-library", { method: "GET", token });
}

export async function apiUpdateFormTemplate(
  token: string,
  key: string,
  definition: RawTemplateDef,
): Promise<{ template: StoredTemplateInfo }> {
  return requestJson(`/api/v1/form-templates/${enc(key)}`, {
    method: "PUT",
    token,
    body: JSON.stringify({ definition }),
  });
}

export async function apiPublishFormTemplate(token: string, key: string): Promise<{ template: StoredTemplateInfo }> {
  return requestJson(`/api/v1/form-templates/${enc(key)}/publish`, { method: "POST", token });
}

export async function apiDeleteFormTemplate(token: string, key: string): Promise<void> {
  await requestJson(`/api/v1/form-templates/${enc(key)}`, { method: "DELETE", token });
}
