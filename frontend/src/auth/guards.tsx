/**
 * Sahifa qo'riqchilari.
 * RequireAuth — kirmagan foydalanuvchi /kirish ga yuboriladi; kirgach o'sha sahifaga qaytadi.
 * Qaytish manzili URL'dan (?next=...) EMAS, router holatidan olinadi: aks holda havola orqali
 * foydalanuvchini begona saytga yo'naltirish mumkin bo'lardi (open redirect).
 */

import { Navigate, Outlet, useLocation } from "react-router";

import { FullScreenSpinner } from "@/components/ui/Spinner";

import { useAuth } from "./useAuth";

export interface FromState {
  from?: string;
}

export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <FullScreenSpinner />;
  if (status === "anonymous") {
    return <Navigate to="/kirish" replace state={{ from: location.pathname + location.search } satisfies FromState} />;
  }
  return <Outlet />;
}

export function GuestOnly() {
  const { status } = useAuth();
  if (status === "loading") return <FullScreenSpinner />;
  if (status === "authenticated") return <Navigate to="/" replace />;
  return <Outlet />;
}

/** Faqat ilova ichidagi manzil ("/..."); "//evil.com" kabi protokolsiz havolalar ham rad etiladi. */
export function safeRedirect(from: unknown): string {
  return typeof from === "string" && from.startsWith("/") && !from.startsWith("//") ? from : "/";
}
