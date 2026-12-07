import { useContext } from "react";

import { AuthContext, type AuthState } from "./AuthProvider";

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth faqat <AuthProvider> ichida ishlaydi");
  return ctx;
}
