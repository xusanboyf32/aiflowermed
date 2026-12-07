import { useQuery } from "@tanstack/react-query";
import { Hourglass, Leaf, ShieldCheck, Stethoscope } from "lucide-react";

import { api } from "@/lib/api";
import type { StreamDiagnosis } from "@/lib/chat";
import { cn } from "@/lib/cn";

/** GET /diagnoses/{id} javobining bizga kerakli qismi */
interface DiagnosisResponse {
  id: string;
  status: StreamDiagnosis["status"];
  message: string;
  top: { disease_id: string; name: string; probability: number }[];
  agronomist: { label_name: string } | null;
  image_urls: string[];
}

export interface DiagnosisView {
  status: StreamDiagnosis["status"];
  diseaseId: string | null;
  name: string | null;
  confidence: number;
  message: string;
  imageUrls: string[];
}

export function fromStream(d: StreamDiagnosis): DiagnosisView {
  return { status: d.status, diseaseId: d.disease_id, name: d.name, confidence: d.confidence,
    message: d.message, imageUrls: d.image_urls ?? [] };
}

function fromResponse(d: DiagnosisResponse): DiagnosisView {
  const best = d.top[0];
  const name = d.status === "reviewed" ? d.agronomist?.label_name ?? null
    : d.status === "diagnosed" ? best?.name ?? null : null;   // ishonchsiz bo'lsa — nom ko'rsatilmaydi
  return { status: d.status, diseaseId: d.status === "diagnosed" ? best?.disease_id ?? null : null, name,
    confidence: best?.probability ?? 0, message: d.message, imageUrls: d.image_urls };
}

/** Tarixdagi xabar uchun — tashxisni backenddan olib keladi (keshlanadi) */
export function useDiagnosis(id: string | null, initial?: DiagnosisView) {
  return useQuery({
    queryKey: ["diagnosis", id],
    queryFn: async ({ signal }) => fromResponse(await api<DiagnosisResponse>(`/diagnoses/${id}`, { signal })),
    enabled: Boolean(id) && !initial,
    initialData: initial,
    staleTime: 60_000,
  });
}

export function DiagnosisCard({ view }: { view: DiagnosisView }) {
  const pct = Math.round(view.confidence * 100);
  const healthy = view.diseaseId === "tomato_healthy";

  if (view.status === "pending_review") {
    return (
      <div className="flex gap-3 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-sm">
        <Hourglass aria-hidden className="mt-0.5 size-4 shrink-0 text-amber-500" />
        <div>
          <p className="font-semibold text-amber-700 dark:text-amber-300">Agronomga yuborildi</p>
          <p className="text-muted">Javob shu suhbatda paydo bo'ladi — bildirishnoma keladi.</p>
        </div>
      </div>
    );
  }

  const Icon = view.status === "reviewed" ? Stethoscope : healthy ? ShieldCheck : Leaf;
  return (
    <div className={cn("rounded-xl border p-3 text-sm",
      healthy ? "border-brand-400/30 bg-brand-500/10" : "border-accent-500/30 bg-accent-500/10")}>
      <div className="flex items-center gap-2">
        <Icon aria-hidden className={cn("size-4", healthy ? "text-brand-400" : "text-accent-400")} />
        <p className="font-semibold">
          {view.status === "reviewed" ? "Agronom xulosasi: " : healthy ? "" : "Tashxis: "}
          {healthy ? "Barg sog'lom ko'rinadi" : view.name}
        </p>
      </div>
      {view.status === "diagnosed" && (
        <div className="mt-2 flex items-center gap-2" title="Model ishonchi">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2" aria-hidden>
            <div className="h-full rounded-full bg-gradient-to-r from-brand-500 to-sky-brand" style={{ width: `${pct}%` }} />
          </div>
          <span className="text-xs text-muted">ishonch {pct}%</span>
        </div>
      )}
    </div>
  );
}
