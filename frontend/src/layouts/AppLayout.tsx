import { ChevronDown, LogOut, MessageSquare, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet } from "react-router";

import { useAuth } from "@/auth/useAuth";
import { NotificationsMenu } from "@/components/NotificationsMenu";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";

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
        <div role="menu" className="card absolute bg-surface right-0 z-20 mt-2 w-48 p-1 shadow-xl">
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

export function AppLayout() {
  return (
    <div className="app-backdrop flex min-h-full flex-col">
      <header className="sticky top-0 z-10 border-b border-line bg-canvas/80 backdrop-blur">
        {/* Balandlik qat'iy (4.25rem) — chat sahifasi qolgan joyni aniq hisoblaydi */}
        <div className="mx-auto flex h-[4.25rem] max-w-6xl items-center justify-between gap-3 px-4 sm:px-6">
          <Link to="/" aria-label="Bosh sahifa"><Logo /></Link>
          <div className="flex items-center gap-2 sm:gap-3">
            <NavLink to="/chat" className={({ isActive }) =>
              `hidden items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition sm:flex ${isActive ? "bg-surface-2 text-ink" : "text-muted hover:text-ink"}`}>
              <MessageSquare aria-hidden className="size-4" /> Chat
            </NavLink>
            <ThemeToggle />
            <NotificationsMenu />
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
