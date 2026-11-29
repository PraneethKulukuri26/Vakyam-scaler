import { apiBaseUrl, ApiError, requestJson } from "./authApi";
import type {
  ClarificationAnswerInput,
  InitialListItemInput,
  ProcessingRunArtifact,
  ProcessingRunResponse,
  RecordingDetailResponse,
  RecordingUploadResponse,
  UseCaseDescriptorItem,
  WorkspaceListArtifact,
  WorkspaceListRevisionItem,
} from "../types/workspace";

export async function apiListUseCases(
  token: string,
): Promise<{ use_cases: UseCaseDescriptorItem[] }> {
  return requestJson("/api/v1/use-cases", {
    method: "GET",
    token,
  });
}

export async function apiListWorkspaceLists(
  token: string,
  workspaceId: string,
): Promise<{ lists: WorkspaceListArtifact[] }> {
  return requestJson(`/api/v1/workspaces/${encodeURIComponent(workspaceId)}/lists`, {
    method: "GET",
    token,
  });
}

export async function apiCreateWorkspaceList(
  token: string,
  workspaceId: string,
  payload: {
    title: string;
    description?: string | null;
    items?: InitialListItemInput[];
  },
): Promise<{ list: WorkspaceListArtifact }> {
  return requestJson(`/api/v1/workspaces/${encodeURIComponent(workspaceId)}/lists`, {
    method: "POST",
    token,
    body: JSON.stringify({
      title: payload.title,
      description: payload.description || null,
      items: payload.items ?? [],
    }),
  });
}

export async function apiAddListItem(
  token: string,
  listId: string,
  payload: {
    expected_revision: number;
    name: string;
    original_name?: string | null;
    category_name?: string;
    quantity?: string | null;
    unit?: string | null;
    description?: string | null;
    checked?: boolean;
  },
): Promise<{ list: WorkspaceListArtifact }> {
  return requestJson(`/api/v1/lists/${encodeURIComponent(listId)}/items`, {
    method: "POST",
    token,
    body: JSON.stringify({
      expected_revision: payload.expected_revision,
      name: payload.name,
      original_name: payload.original_name ?? payload.name,
      category_name: payload.category_name || "General",
      quantity: payload.quantity ?? null,
      unit: payload.unit ?? null,
      description: payload.description ?? null,
      checked: payload.checked ?? false,
    }),
  });
}

export async function apiToggleListItemChecked(
  token: string,
  listId: string,
  itemId: string,
  expectedRevision: number,
  checked: boolean,
): Promise<{ list: WorkspaceListArtifact }> {
  return requestJson(
    `/api/v1/lists/${encodeURIComponent(listId)}/items/${encodeURIComponent(itemId)}`,
    {
      method: "PATCH",
      token,
      body: JSON.stringify({
        expected_revision: expectedRevision,
        checked,
      }),
    },
  );
}

export async function apiDeleteListItem(
  token: string,
  listId: string,
  itemId: string,
  expectedRevision: number,
): Promise<{ list: WorkspaceListArtifact }> {
  return requestJson(
    `/api/v1/lists/${encodeURIComponent(listId)}/items/${encodeURIComponent(itemId)}?expected_revision=${expectedRevision}`,
    {
      method: "DELETE",
      token,
    },
  );
}

export async function apiDeleteWorkspaceList(token: string, listId: string): Promise<void> {
  await requestJson(`/api/v1/lists/${encodeURIComponent(listId)}`, {
    method: "DELETE",
    token,
  });
}

export async function apiExportWorkspaceList(
  token: string,
  listId: string,
  format: "md" | "txt" | "json" | "csv",
): Promise<{ content: string; filename: string }> {
  const response = await fetch(
    `${apiBaseUrl}/api/v1/lists/${encodeURIComponent(listId)}/export?format=${format}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
    },
  );
  if (!response.ok) {
    throw new ApiError("Could not export list right now.", response.status, `HTTP_${response.status}`);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `vakyam-list.${format}`;
  const content = await response.text();
  return { content, filename };
}

export async function apiGetListRevisions(
  token: string,
  listId: string,
): Promise<{ revisions: WorkspaceListRevisionItem[] }> {
  return requestJson(`/api/v1/lists/${encodeURIComponent(listId)}/revisions`, {
    method: "GET",
    token,
  });
}

export async function apiRestoreListRevision(
  token: string,
  listId: string,
  revisionId: string,
  expectedRevision: number,
): Promise<{ list: WorkspaceListArtifact }> {
  return requestJson(
    `/api/v1/lists/${encodeURIComponent(listId)}/restore/${encodeURIComponent(revisionId)}`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ expected_revision: expectedRevision }),
    },
  );
}

export async function apiUploadWorkspaceRecording(
  token: string,
  workspaceId: string,
  file: Blob,
  filename: string,
  options?: {
    autoTranscribe?: boolean;
    language?: string | null;
    autoDetectLanguage?: boolean;
    mode?: "transcribe" | "codemix" | "translate";
    vocabularyHints?: string[];
  },
): Promise<RecordingUploadResponse> {
  const form = new FormData();
  form.append("file", file, filename);
  form.append("auto_transcribe", String(options?.autoTranscribe ?? true));
  form.append("auto_detect_language", String(options?.autoDetectLanguage ?? true));
  form.append("mode", options?.mode ?? "codemix");
  if (options?.language) {
    form.append("language", options.language);
  }
  if (options?.vocabularyHints && options.vocabularyHints.length > 0) {
    form.append("vocabulary_hints", JSON.stringify(options.vocabularyHints));
  }

  let response: Response;
  try {
    response = await fetch(
      `${apiBaseUrl}/api/v1/workspaces/${encodeURIComponent(workspaceId)}/recordings`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: form,
      },
    );
  } catch {
    throw new ApiError(
      "Unable to reach Vakyam recording service. Please verify the backend service is running.",
      0,
      "NETWORK_ERROR",
    );
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const errBody = payload as { error?: { code?: string; message?: string } } | null;
    throw new ApiError(
      errBody?.error?.message || "Could not upload audio recording.",
      response.status,
      errBody?.error?.code || `HTTP_${response.status}`,
    );
  }

  return payload as RecordingUploadResponse;
}

export async function apiTranscribeRecording(
  token: string,
  recordingId: string,
  options?: {
    language?: string | null;
    autoDetectLanguage?: boolean;
    mode?: "transcribe" | "codemix" | "translate";
    vocabularyHints?: string[];
  },
): Promise<RecordingDetailResponse> {
  return requestJson(`/api/v1/recordings/${encodeURIComponent(recordingId)}/transcribe`, {
    method: "POST",
    token,
    body: JSON.stringify({
      language: options?.language ?? null,
      auto_detect_language: options?.autoDetectLanguage ?? true,
      mode: options?.mode ?? "codemix",
      include_segments: false,
      vocabulary_hints: options?.vocabularyHints ?? null,
    }),
  });
}

export async function apiExecuteUseCase(
  token: string,
  workspaceId: string,
  useCaseId: string,
  payload: {
    recording_id: string;
    idempotency_key: string;
    transcription_attempt_id?: string | null;
    target_list_id?: string | null;
    retry_of_run_id?: string | null;
  },
): Promise<ProcessingRunResponse> {
  return requestJson(
    `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/use-cases/${encodeURIComponent(useCaseId)}/execute`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export async function apiGetProcessingRun(
  token: string,
  runId: string,
): Promise<ProcessingRunResponse> {
  return requestJson(`/api/v1/processing-runs/${encodeURIComponent(runId)}`, {
    method: "GET",
    token,
  });
}

export async function apiListWorkspaceProcessingRuns(
  token: string,
  workspaceId: string,
): Promise<{ runs: ProcessingRunArtifact[] }> {
  return requestJson(`/api/v1/workspaces/${encodeURIComponent(workspaceId)}/processing-runs`, {
    method: "GET",
    token,
  });
}

export async function apiSubmitClarification(
  token: string,
  runId: string,
  answers: ClarificationAnswerInput[],
): Promise<ProcessingRunResponse> {
  return requestJson(`/api/v1/processing-runs/${encodeURIComponent(runId)}/clarify`, {
    method: "POST",
    token,
    body: JSON.stringify({ answers }),
  });
}

export async function apiCancelProcessingRun(
  token: string,
  runId: string,
): Promise<ProcessingRunResponse> {
  return requestJson(`/api/v1/processing-runs/${encodeURIComponent(runId)}/cancel`, {
    method: "POST",
    token,
  });
}

/** Remove a timeline entry; the server also deletes its audio when nothing else uses it. */
export async function apiDeleteProcessingRun(token: string, runId: string): Promise<void> {
  await requestJson(`/api/v1/processing-runs/${encodeURIComponent(runId)}`, {
    method: "DELETE",
    token,
  });
}

/** Delete a saved recording and its audio file. */
export async function apiDeleteRecording(token: string, recordingId: string): Promise<void> {
  await requestJson(`/api/v1/recordings/${encodeURIComponent(recordingId)}`, {
    method: "DELETE",
    token,
  });
}
