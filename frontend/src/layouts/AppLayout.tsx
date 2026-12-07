import { useQuery } from "@tanstack/react-query";
import { Bell, ChevronDown, LogOut, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Outlet } from "react-router";

import { useAuth } from "@/auth/useAuth";
import { IconButton } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { api } from "@/lib/api";
import type { UnreadCount } from "@/lib/types";

export function displayName(user: { first_name: string | null; username: string } | null): string {
  return user?.first_name?.trim() || user?.username || "";
}

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const name = displayName(user);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex items-center gap-3 rounded-xl px-2 py-1.5 transition hover:bg-surface-2"
      >
        <span className="relative grid size-10 place-items-center rounded-full bg-gradient-to-br from-accent-500 to-accent-600 font-semibold text-white">
          {name.charAt(0).toUpperCase()}
          <span aria-hidden className="absolute bottom-0 right-0 size-2.5 rounded-full bg-brand-500 ring-2 ring-canvas" />
        </span>
        <span className="hidden text-left leading-tight sm:block">
          <span className="block max-w-40 truncate text-sm font-semibold">{name}</span>
          <span className="block text-xs text-muted">Dehqon</span>
        </span>
        <ChevronDown aria-hidden className="size-4 text-muted" />
      </button>
      {open && (
        <div role="menu" className="card absolute right-0 z-20 mt-2 w-48 p-1 shadow-xl">
          <Link
            role="menuitem"
            to="/profil"
            onClick={() => setOpen(false)}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-ink hover:bg-surface-2"
          >
            <UserRound aria-hidden className="size-4" /> Profil
          </Link>
          <button
            role="menuitem"
            onClick={() => void logout()}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-red-400 hover:bg-surface-2"
          >
            <LogOut aria-hidden className="size-4" /> Chiqish
          </button>
        </div>
      )}
    </div>
  );
}

function NotificationBell() {
  // Polling: har 30 soniyada. Tab yopiq/fon rejimida — so'ramaydi (react-query o'zi to'xtatadi)
  const { data } = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: ({ signal }) => api<UnreadCount>("/notifications/unread-count", { signal }),
    refetchInterval: 30_000,
  });
  const count = data?.count ?? 0;
  return (
    <IconButton aria-label={count ? `Bildirishnomalar: ${count} ta yangi` : "Bildirishnomalar"}>
      <Bell className="size-5" />
      {count > 0 && (
        <span className="absolute -right-1 -top-1 grid min-w-5 place-items-center rounded-full bg-brand-500 px-1 text-xs font-bold text-white">
          {count > 9 ? "9+" : count}
        </span>
      )}
    </IconButton>
  );
}

export function AppLayout() {
  return (
    <div className="app-backdrop flex min-h-full flex-col">
      <header className="sticky top-0 z-10 border-b border-line bg-canvas/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link to="/" aria-label="Bosh sahifa"><Logo /></Link>
          <div className="flex items-center gap-2 sm:gap-3">
            <ThemeToggle />
            <NotificationBell />
            <UserMenu />
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
}
