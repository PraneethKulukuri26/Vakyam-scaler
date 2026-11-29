import type {
  UserAccount,
  VoiceProfileDictionary,
  VoiceRecordItem,
  WorkspaceItem,
} from "../types/auth";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

interface ErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
  detail?: unknown;
}

export async function requestJson<T>(
  path: string,
  options: RequestInit & { token?: string | null } = {},
): Promise<T> {
  const { token, headers, ...rest } = options;
  const reqHeaders = new Headers(headers);
  if (!reqHeaders.has("Content-Type") && rest.body && !(rest.body instanceof FormData)) {
    reqHeaders.set("Content-Type", "application/json");
  }
  if (token) {
    reqHeaders.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...rest,
      headers: reqHeaders,
    });
  } catch {
    throw new ApiError(
      "Unable to reach Vakyam authentication server. Please verify the backend service is running.",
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
    const errBody = payload as ErrorEnvelope | null;
    const message =
      errBody?.error?.message ||
      (response.status >= 500
        ? "Vakyam service encountered an internal error. Please try again shortly."
        : "Request could not be completed. Please review your input.");
    const code = errBody?.error?.code || `HTTP_${response.status}`;
    throw new ApiError(message, response.status, code);
  }

  return payload as T;
}

export async function apiIdentify(identifier: string): Promise<{
  normalized_identifier: string;
  registered: boolean;
}> {
  return requestJson("/api/v1/auth/identify", {
    method: "POST",
    body: JSON.stringify({ identifier }),
  });
}

export async function apiRegister(params: {
  identifier: string;
  password: string;
  displayName?: string;
}): Promise<{ access_token: string; expires_at: string; user: UserAccount }> {
  return requestJson("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({
      identifier: params.identifier,
      password: params.password,
      display_name: params.displayName || null,
    }),
  });
}

export async function apiLogin(params: {
  identifier: string;
  password: string;
}): Promise<{ access_token: string; expires_at: string; user: UserAccount }> {
  return requestJson("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({
      identifier: params.identifier,
      password: params.password,
    }),
  });
}

export async function apiLogout(token: string): Promise<void> {
  await requestJson("/api/v1/auth/logout", {
    method: "POST",
    token,
  });
}

export async function apiGetMe(token: string): Promise<{ user: UserAccount }> {
  return requestJson("/api/v1/auth/me", {
    method: "GET",
    token,
  });
}

export async function apiSaveProfile(
  token: string,
  dictionary: VoiceProfileDictionary,
  displayName?: string,
): Promise<{ user: UserAccount }> {
  return requestJson("/api/v1/auth/profile", {
    method: "PUT",
    token,
    body: JSON.stringify({
      display_name: displayName || null,
      dictionary,
    }),
  });
}

export async function apiListRecords(token: string): Promise<{ records: VoiceRecordItem[] }> {
  return requestJson("/api/v1/auth/records", {
    method: "GET",
    token,
  });
}

export async function apiListWorkspaces(token: string): Promise<{ workspaces: WorkspaceItem[] }> {
  return requestJson("/api/v1/auth/workspaces", {
    method: "GET",
    token,
  });
}

export async function apiCreateWorkspace(
  token: string,
  name: string,
): Promise<{ workspace: WorkspaceItem }> {
  return requestJson("/api/v1/auth/workspaces", {
    method: "POST",
    token,
    body: JSON.stringify({ name }),
  });
}

export async function apiGetWorkspace(
  token: string,
  workspaceId: string,
): Promise<{ workspace: WorkspaceItem }> {
  return requestJson(`/api/v1/auth/workspaces/${encodeURIComponent(workspaceId)}`, {
    method: "GET",
    token,
  });
}

export const apiBaseUrl = API_BASE;
