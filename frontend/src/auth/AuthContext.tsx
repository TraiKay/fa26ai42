import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState
} from "react";

import type { AuthApi, CurrentUser } from "../api/client";
import { clearAccessToken, readAccessToken, writeAccessToken } from "./storage";

export type AuthStatus = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: AuthStatus;
  user: CurrentUser | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

interface AuthProviderProps {
  api: AuthApi;
  children: ReactNode;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider = ({ api, children }: AuthProviderProps) => {
  const initialToken = useRef(readAccessToken());
  const [status, setStatus] = useState<AuthStatus>(initialToken.current ? "loading" : "anonymous");
  const [user, setUser] = useState<CurrentUser | null>(null);

  const logout = useCallback(() => {
    clearAccessToken();
    setUser(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    api.setUnauthorizedHandler(logout);
    return () => api.setUnauthorizedHandler(() => undefined);
  }, [api, logout]);

  useEffect(() => {
    if (initialToken.current === null) {
      return;
    }
    let active = true;
    void api
      .getCurrentUser()
      .then((currentUser) => {
        if (active) {
          setUser(currentUser);
          setStatus("authenticated");
        }
      })
      .catch(() => {
        if (active) {
          logout();
        }
      });
    return () => {
      active = false;
    };
  }, [api, logout]);

  const login = useCallback(
    async (username: string, password: string) => {
      setStatus("loading");
      try {
        const token = await api.login(username, password);
        writeAccessToken(token.access_token);
        const currentUser = await api.getCurrentUser();
        setUser(currentUser);
        setStatus("authenticated");
      } catch (error) {
        logout();
        throw error;
      }
    },
    [api, logout]
  );

  const value = useMemo(
    () => ({ status, user, login, logout }),
    [status, user, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error("useAuth phải được dùng bên trong AuthProvider");
  }
  return context;
};
