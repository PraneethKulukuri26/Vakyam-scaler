import { createContext, useContext } from "react";
import type {
  UserAccount,
  VoiceProfileDictionary,
  VoiceRecordItem,
  WorkspaceItem,
} from "../types/auth";

export interface AuthContextValue {
  token: string | null;
  user: UserAccount | null;
  isRestoring: boolean;
  identifyAccount: (rawIdentifier: string) => Promise<{
    normalized_identifier: string;
    registered: boolean;
  }>;
  registerAccount: (
    rawIdentifier: string,
    password: string,
    displayName?: string,
  ) => Promise<UserAccount>;
  loginAccount: (rawIdentifier: string, password: string) => Promise<UserAccount>;
  saveDictionary: (
    dictionary: VoiceProfileDictionary,
    updatedName?: string,
  ) => Promise<UserAccount>;
  fetchRecords: () => Promise<VoiceRecordItem[]>;
  fetchWorkspaces: () => Promise<WorkspaceItem[]>;
  createWorkspace: (name: string) => Promise<WorkspaceItem>;
  fetchWorkspace: (workspaceId: string) => Promise<WorkspaceItem>;
  signOut: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
