import { useEffect, useState, type ReactNode } from "react";
import { AuthContext } from "../hooks/useAuth";
import {
  apiCreateWorkspace,
  apiGetMe,
  apiGetWorkspace,
  apiIdentify,
  apiListRecords,
  apiListWorkspaces,
  apiLogin,
  apiLogout,
  apiRegister,
  apiSaveProfile,
} from "../services/authApi";
import type {
  UserAccount,
  VoiceProfileDictionary,
  VoiceRecordItem,
  WorkspaceItem,
} from "../types/auth";

const TOKEN_STORAGE_KEY = "vakyam_access_token_v1";

function readStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage unavailability cleanly.
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => readStoredToken());
  const [user, setUser] = useState<UserAccount | null>(null);
  const [isRestoring, setIsRestoring] = useState<boolean>(() => readStoredToken() !== null);

  useEffect(() => {
    let active = true;
    if (!token) {
      setIsRestoring(false);
      return;
    }

    apiGetMe(token)
      .then((res) => {
        if (active) {
          setUser(res.user);
        }
      })
      .catch(() => {
        if (active) {
          writeStoredToken(null);
          setToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (active) {
          setIsRestoring(false);
        }
      });

    return () => {
      active = false;
    };
  }, [token]);

  const identifyAccount = async (rawIdentifier: string) => {
    return apiIdentify(rawIdentifier);
  };

  const registerAccount = async (
    rawIdentifier: string,
    password: string,
    displayName?: string,
  ): Promise<UserAccount> => {
    const res = await apiRegister({
      identifier: rawIdentifier,
      password,
      displayName,
    });
    writeStoredToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  };

  const loginAccount = async (
    rawIdentifier: string,
    password: string,
  ): Promise<UserAccount> => {
    const res = await apiLogin({
      identifier: rawIdentifier,
      password,
    });
    writeStoredToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  };

  const saveDictionary = async (
    dictionary: VoiceProfileDictionary,
    updatedName?: string,
  ): Promise<UserAccount> => {
    if (!token) {
      throw new Error("Your session has expired. Please sign in again.");
    }
    const res = await apiSaveProfile(token, dictionary, updatedName);
    setUser(res.user);
    return res.user;
  };

  const fetchRecords = async (): Promise<VoiceRecordItem[]> => {
    if (!token) {
      return [];
    }
    const res = await apiListRecords(token);
    return res.records;
  };

  const fetchWorkspaces = async (): Promise<WorkspaceItem[]> => {
    if (!token) {
      return [];
    }
    const res = await apiListWorkspaces(token);
    return res.workspaces;
  };

  const createWorkspace = async (name: string): Promise<WorkspaceItem> => {
    if (!token) {
      throw new Error("Your session has expired. Please sign in again.");
    }
    const res = await apiCreateWorkspace(token, name);
    return res.workspace;
  };

  const fetchWorkspace = async (workspaceId: string): Promise<WorkspaceItem> => {
    if (!token) {
      throw new Error("Your session has expired. Please sign in again.");
    }
    const res = await apiGetWorkspace(token, workspaceId);
    return res.workspace;
  };

  const signOut = async () => {
    const activeToken = token;
    writeStoredToken(null);
    setToken(null);
    setUser(null);
    if (activeToken) {
      try {
        await apiLogout(activeToken);
      } catch {
        // Local session state already cleared safely.
      }
    }
  };

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        isRestoring,
        identifyAccount,
        registerAccount,
        loginAccount,
        saveDictionary,
        fetchRecords,
        fetchWorkspaces,
        createWorkspace,
        fetchWorkspace,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
