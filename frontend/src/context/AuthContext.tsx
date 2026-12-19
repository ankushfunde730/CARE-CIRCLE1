import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, createWebSocket, getToken, setToken } from "@/lib/api";
import { setAppLanguage } from "@/i18n";
import type { AppNotification, User, UserRole } from "@/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  notifications: AppNotification[];
  unreadCount: number;
  lastEventTick: number;
  login: (email: string, password: string) => Promise<User>;
  demoLogin: (role: UserRole) => Promise<User>;
  register: (payload: {
    full_name: string;
    email: string;
    phone: string;
    password: string;
    role: UserRole;
    relationship_label?: string;
    preferred_language?: "en" | "hi";
  }) => Promise<User>;
  logout: () => void;
  updateLanguage: (lang: "en" | "hi") => Promise<void>;
  updateVoiceRate: (rate: string) => Promise<void>;
  refreshNotifications: () => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
  triggerRefresh: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [lastEventTick, setLastEventTick] = useState(0);

  const triggerRefresh = useCallback(() => setLastEventTick((t) => t + 1), []);

  const refreshNotifications = useCallback(async () => {
    if (!getToken()) return;
    try {
      const list = await apiRequest<AppNotification[]>("/api/notifications");
      setNotifications(list);
    } catch {
      // ignore transient
    }
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    apiRequest<User>("/api/auth/me")
      .then((me) => {
        setUser(me);
        if (me.preferred_language) {
          setAppLanguage(me.preferred_language);
        }
        refreshNotifications();
      })
      .catch(() => {
        setToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, [refreshNotifications]);

  // WebSocket live updates
  useEffect(() => {
    const token = getToken();
    if (!user || !token) return;
    const ws = createWebSocket(token);
    if (!ws) return;
    ws.onmessage = () => {
      refreshNotifications();
      triggerRefresh();
    };
    return () => {
      ws.close();
    };
  }, [user, refreshNotifications, triggerRefresh]);

  const handleAuthSuccess = useCallback(
    async (res: { access_token: string; user: User }) => {
      setToken(res.access_token);
      setUser(res.user);
      if (res.user.preferred_language) {
        setAppLanguage(res.user.preferred_language);
      }
      await refreshNotifications();
      triggerRefresh();
      return res.user;
    },
    [refreshNotifications, triggerRefresh]
  );

  const login = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    return handleAuthSuccess(res);
  };

  const demoLogin = async (role: UserRole) => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ role }),
    });
    return handleAuthSuccess(res);
  };

  const register = async (payload: {
    full_name: string;
    email: string;
    phone: string;
    password: string;
    role: UserRole;
    relationship_label?: string;
    preferred_language?: "en" | "hi";
  }) => {
    const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return handleAuthSuccess(res);
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setNotifications([]);
  };

  const updateLanguage = async (lang: "en" | "hi") => {
    setAppLanguage(lang);
    if (user) {
      try {
        const updated = await apiRequest<User>("/api/auth/preferences", {
          method: "PATCH",
          body: JSON.stringify({ preferred_language: lang }),
        });
        setUser(updated);
      } catch {
        // keep local selection
      }
    }
  };

  const updateVoiceRate = async (rate: string) => {
    if (user) {
      try {
        const updated = await apiRequest<User>("/api/auth/preferences", {
          method: "PATCH",
          body: JSON.stringify({
            preferred_language: user.preferred_language,
            voice_rate: rate,
          }),
        });
        setUser(updated);
      } catch {
        // ignore
      }
    }
  };

  const markAllNotificationsRead = async () => {
    await apiRequest("/api/notifications/read-all", { method: "POST" });
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
  };

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        notifications,
        unreadCount,
        lastEventTick,
        login,
        demoLogin,
        register,
        logout,
        updateLanguage,
        updateVoiceRate,
        refreshNotifications,
        markAllNotificationsRead,
        triggerRefresh,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
