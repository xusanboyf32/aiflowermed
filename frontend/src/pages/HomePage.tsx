import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Camera, Gauge, Sparkles } from "lucide-react";
import { Link } from "react-router";

import { useAuth } from "@/auth/useAuth";
import { displayName } from "@/layouts/AppLayout";
import { api } from "@/lib/api";
import type { Usage } from "@/lib/types";

function UsageCard() {
  const { data, isPending } = useQuery({
    queryKey: ["usage"],
    queryFn: ({ signal }) => api<Usage>("/conversations/usage", { signal }),
  });
  const pct = data ? Math.min(100, Math.round((data.used / Math.max(data.limit, 1)) * 100)) : 0;
  return (
    <div className="card flex items-center gap-4 p-4">
      <span className="grid size-11 place-items-center rounded-xl bg-surface-2 text-brand-400">
        <Gauge aria-hidden className="size-5" />
      </span>
      <div className="min-w-40">
        <p className="font-display text-2xl font-bold">
          {isPending ? "…" : `${data?.used ?? 0}/${data?.limit ?? 0}`}
        </p>
        <p className="text-sm text-muted">Bugungi savollar</p>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden>
          <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-sky-brand" style={{ width: `${pct}%` }} />
        </div>
      </div>
    </div>
  );
}

export function HomePage() {
  const { user } = useAuth();
  return (
    <div className="space-y-8">
      <section className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="flex items-center gap-2 text-sm font-medium text-accent-400">
            <Sparkles aria-hidden className="size-4" /> Xush kelibsiz
          </p>
          <h1 className="mt-1 text-4xl font-bold tracking-tight">Salom, {displayName(user)}!</h1>
          <p className="mt-2 text-muted">Ekiningiz haqida savol bering yoki kasal barg rasmini yuboring.</p>
        </div>
        <UsageCard />
      </section>

      <Link
        to="/chat"
        className="group relative block overflow-hidden rounded-card border border-accent-500/40 bg-gradient-to-r from-accent-600/30 via-fuchsia-900/20 to-cyan-800/30 p-6 transition hover:border-accent-400/70 sm:p-8"
      >
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
          <span className="grid size-20 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-accent-500 to-accent-600 text-white shadow-xl shadow-accent-600/30">
            <Camera aria-hidden className="size-9" />
          </span>
          <div className="flex-1">
            <p className="text-sm font-medium text-accent-400">AI agronom</p>
            <h2 className="mt-1 text-2xl font-bold sm:text-3xl">Barg rasmini yuboring</h2>
            <p className="mt-1 text-muted">Kasallik, nima qilish kerakligi va rasmiy dozalar — bitta suhbatda.</p>
          </div>
          <span aria-hidden className="grid size-14 place-items-center rounded-2xl border border-line bg-surface-2/60 text-accent-400 transition group-hover:translate-x-1">
            <ArrowRight className="size-6" />
          </span>
        </div>
      </Link>
    </div>
  );
}
