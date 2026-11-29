import { requestJson } from "./authApi";
import type {
  EntryKind,
  KhataBook,
  KhataCustomerDetail,
  KhataDayLog,
  KhataRun,
  KhataShareLink,
  PublicKhata,
} from "../types/khata";

const enc = encodeURIComponent;
const base = (workspaceId: string) => `/api/v1/workspaces/${enc(workspaceId)}/khata`;

type Envelope<T> = { success: boolean; data: T };
export type KhataRunResult = { run: KhataRun; book: KhataBook };

export async function apiGetKhata(token: string, workspaceId: string): Promise<KhataBook> {
  return (await requestJson<Envelope<KhataBook>>(base(workspaceId), { method: "GET", token })).data;
}

export async function apiGetKhataCustomer(
  token: string,
  workspaceId: string,
  customerId: string,
): Promise<KhataCustomerDetail> {
  return (
    await requestJson<Envelope<KhataCustomerDetail>>(`${base(workspaceId)}/customers/${enc(customerId)}`, {
      method: "GET",
      token,
    })
  ).data;
}

export async function apiKhataSpeak(
  token: string,
  workspaceId: string,
  payload: {
    idempotency_key: string;
    recording_id?: string | null;
    transcription_attempt_id?: string | null;
    text?: string | null;
  },
): Promise<KhataRunResult> {
  return (
    await requestJson<Envelope<KhataRunResult>>(`${base(workspaceId)}/speak`, {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    })
  ).data;
}

export async function apiKhataAnswer(
  token: string,
  workspaceId: string,
  runId: string,
  answers: { question_id: string; value: string }[],
): Promise<KhataRunResult> {
  return (
    await requestJson<Envelope<KhataRunResult>>(`${base(workspaceId)}/runs/${enc(runId)}/answer`, {
      method: "POST",
      token,
      body: JSON.stringify({ answers }),
    })
  ).data;
}

export async function apiKhataUndo(token: string, workspaceId: string, runId: string): Promise<KhataRunResult> {
  return (
    await requestJson<Envelope<KhataRunResult>>(`${base(workspaceId)}/runs/${enc(runId)}/undo`, {
      method: "POST",
      token,
    })
  ).data;
}

export async function apiKhataAddEntry(
  token: string,
  workspaceId: string,
  payload: { kind: EntryKind; amount: string; customer_id?: string; customer_name?: string; description?: string },
): Promise<KhataCustomerDetail> {
  return (
    await requestJson<Envelope<KhataCustomerDetail>>(`${base(workspaceId)}/entries`, {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    })
  ).data;
}

export async function apiKhataUpdateEntry(
  token: string,
  workspaceId: string,
  entryId: string,
  amount: string,
): Promise<KhataCustomerDetail> {
  return (
    await requestJson<Envelope<KhataCustomerDetail>>(`${base(workspaceId)}/entries/${enc(entryId)}`, {
      method: "PATCH",
      token,
      body: JSON.stringify({ amount }),
    })
  ).data;
}

export async function apiKhataDeleteEntry(
  token: string,
  workspaceId: string,
  entryId: string,
): Promise<KhataCustomerDetail> {
  return (
    await requestJson<Envelope<KhataCustomerDetail>>(`${base(workspaceId)}/entries/${enc(entryId)}`, {
      method: "DELETE",
      token,
    })
  ).data;
}

export async function apiKhataUpdateCustomer(
  token: string,
  workspaceId: string,
  customerId: string,
  payload: { name?: string; phone?: string },
): Promise<KhataCustomerDetail> {
  return (
    await requestJson<Envelope<KhataCustomerDetail>>(`${base(workspaceId)}/customers/${enc(customerId)}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(payload),
    })
  ).data;
}

export async function apiKhataDeleteCustomer(token: string, workspaceId: string, customerId: string): Promise<void> {
  await requestJson(`${base(workspaceId)}/customers/${enc(customerId)}`, { method: "DELETE", token });
}

/** One day's item log (India time); omit date for today. */
export async function apiKhataLog(token: string, workspaceId: string, date?: string): Promise<KhataDayLog> {
  const query = date ? `?date=${enc(date)}` : "";
  return (await requestJson<Envelope<KhataDayLog>>(`${base(workspaceId)}/log${query}`, { method: "GET", token })).data;
}

const linkPath = (workspaceId: string, customerId: string) =>
  `${base(workspaceId)}/customers/${enc(customerId)}/share-link`;

export async function apiGetShareLink(token: string, workspaceId: string, customerId: string): Promise<KhataShareLink | null> {
  return (await requestJson<{ link: KhataShareLink | null }>(linkPath(workspaceId, customerId), { method: "GET", token })).link;
}

export async function apiCreateShareLink(token: string, workspaceId: string, customerId: string): Promise<KhataShareLink> {
  const res = await requestJson<{ link: KhataShareLink }>(linkPath(workspaceId, customerId), { method: "POST", token });
  return res.link;
}

export async function apiRevokeShareLink(token: string, workspaceId: string, customerId: string): Promise<void> {
  await requestJson(linkPath(workspaceId, customerId), { method: "DELETE", token });
}

/** Public, no login: the customer's own account behind an acknowledgement link. */
export async function apiPublicKhata(linkToken: string): Promise<PublicKhata> {
  return (await requestJson<Envelope<PublicKhata>>(`/api/v1/public/khata/${enc(linkToken)}`, { method: "GET" })).data;
}

/** Full link a customer can open, e.g. https://app.example/k/AbC… */
export function shareLinkUrl(linkToken: string): string {
  return `${window.location.origin}/k/${linkToken}`;
}
