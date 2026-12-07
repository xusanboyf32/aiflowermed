/**
 * Kim kirgan — butun ilova uchun bitta joyda.
 *
 * Sahifa ochilganda: refresh cookie bilan sessiya tiklanadi (foydalanuvchi qayta kirmaydi).
 * Bir nechta tab: biri "Chiqish" bosilsa — boshqalari ham chiqadi (BroadcastChannel).
 */

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { api, clearSession, onSessionChange, refreshAccessToken, setSession } from "@/lib/api";
import type { TokenResponse, User } from "@/lib/types";

type Status = "loading" | "authenticated" | "anonymous";

export interface AuthState {
  status: Status;
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Profil o'zgarganda (PATCH /auth/me) — sarlavhadagi ism darhol yangilansin */
  updateUser: (user: User) => void;
  /** Parol o'zgarganda backend yangi access token beradi (eski tokenlar bekor bo'ladi) */
  applyToken: (data: TokenResponse) => void;
}

export const AuthContext = createContext<AuthState | null>(null);

const CHANNEL = "aifm-auth";
type Message = { type: "login" } | { type: "logout" };


export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<User | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);

  const applyUser = useCallback((next: User | null) => {
    setUser(next);
    setStatus(next ? "authenticated" : "anonymous");
    if (!next) queryClient.clear(); // boshqa foydalanuvchining keshlangan ma'lumoti qolmasin
  }, [queryClient]);

  // Sahifa ochilganda — sessiyani tiklash; refresh natijasini kuzatish
  useEffect(() => {
    const unsubscribe = onSessionChange(applyUser);
    void refreshAccessToken().then((token) => {
      if (!token) applyUser(null);
    });
    return () => {
      unsubscribe();
    };
  }, [applyUser]);

  // Boshqa tablardan xabar. Kanal effekt ichida ochiladi va yopiladi (StrictMode'da ham to'g'ri ishlaydi)
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const ch = new BroadcastChannel(CHANNEL);
    ch.addEventListener("message", (e: MessageEvent<Message>) => {
      if (e.data.type === "logout") {
        clearSession();
        applyUser(null);
      } else if (e.data.type === "login") {
        void refreshAccessToken();
      }
    });
    channel.current = ch;
    return () => {
      ch.close();
      channel.current = null;
    };
  }, [applyUser]);

  const login = useCallback(async (username: string, password: string) => {
    const data = await api<TokenResponse>("/auth/login", {
      method: "POST", json: { username: username.trim(), password }, auth: false,
    });
    setSession(data);
    applyUser(data.user);
    channel.current?.postMessage({ type: "login" } satisfies Message);
  }, [applyUser]);

  const register = useCallback(async (username: string, password: string) => {
    await api<User>("/auth/register", { method: "POST", json: { username: username.trim(), password }, auth: false });
    await login(username, password);
  }, [login]);

  const logout = useCallback(async () => {
    try {
      await api<void>("/auth/logout", { method: "POST", auth: false }); // cookie'dagi refresh bekor qilinadi
    } catch {
      // tarmoq bo'lmasa ham lokal sessiya baribir tozalanadi
    }
    clearSession();
    applyUser(null);
    channel.current?.postMessage({ type: "logout" } satisfies Message);
  }, [applyUser]);

  const updateUser = useCallback((next: User) => setUser(next), []);
  const applyToken = useCallback((data: TokenResponse) => {
    setSession(data);
    setUser(data.user);
  }, []);

  const value = useMemo(
    () => ({ status, user, login, register, logout, updateUser, applyToken }),
    [status, user, login, register, logout, updateUser, applyToken],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
