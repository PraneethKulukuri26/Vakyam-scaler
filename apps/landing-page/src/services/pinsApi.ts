import { requestJson } from "./authApi";

export type PinItemType = "list" | "form";

export interface WorkspacePin {
  item_type: PinItemType;
  item_id: string;
  pinned_at: string;
}

const enc = encodeURIComponent;

export async function apiListPins(token: string, workspaceId: string): Promise<{ pins: WorkspacePin[] }> {
  return requestJson(`/api/v1/workspaces/${enc(workspaceId)}/pins`, { method: "GET", token });
}

export async function apiPinItem(
  token: string,
  workspaceId: string,
  itemType: PinItemType,
  itemId: string,
): Promise<{ pin: WorkspacePin }> {
  return requestJson(`/api/v1/workspaces/${enc(workspaceId)}/pins/${itemType}/${enc(itemId)}`, {
    method: "PUT",
    token,
  });
}

export async function apiUnpinItem(
  token: string,
  workspaceId: string,
  itemType: PinItemType,
  itemId: string,
): Promise<void> {
  await requestJson(`/api/v1/workspaces/${enc(workspaceId)}/pins/${itemType}/${enc(itemId)}`, {
    method: "DELETE",
    token,
  });
}
