import { AlertTriangle, Sprout, UserCog } from "lucide-react";

import type { Message, Source } from "@/lib/chat";
import { cn } from "@/lib/cn";
import { RichText } from "@/lib/richText";
import { clockTime } from "@/lib/time";

import { DiagnosisCard, useDiagnosis, type DiagnosisView } from "./DiagnosisCard";
import { DosesCard } from "./DosesCard";

export interface ChatItem extends Message {
  /** Hozirgina yuborilgan rasmlar (serverdan javob kelguncha lokal ko'rinish) */
  localImages?: string[];
  /** SSE "start"dagi tashxis — qayta so'rov yubormaslik uchun */
  diagnosis?: DiagnosisView;
  sources?: Source[];
  streaming?: boolean;
}

const PHOTO_PLACEHOLDER = "📎 Rasm yuborildi";

function UserMessage({ item }: { item: ChatItem }) {
  const { data: diagnosis } = useDiagnosis(item.diagnosis_id, item.diagnosis);
  const images = item.localImages ?? diagnosis?.imageUrls ?? [];
  const text = item.content === PHOTO_PLACEHOLDER && images.length ? "" : item.content;
  return (
    <div className="ml-auto flex max-w-[85%] flex-col items-end gap-2 sm:max-w-[70%]">
      {images.length > 0 && (
        <div className="flex flex-wrap justify-end gap-2">
          {images.map((src, i) => (
            <img key={src} src={src} alt={`Yuborilgan rasm ${i + 1}`} loading="lazy"
              className="size-28 rounded-xl border border-line object-cover sm:size-32" />
          ))}
        </div>
      )}
      {text && (
        <div className="rounded-2xl rounded-br-md bg-gradient-to-br from-brand-600 to-cyan-600 px-4 py-2.5 text-white">
          <p className="whitespace-pre-wrap">{text}</p>
        </div>
      )}
      {diagnosis && <div className="w-full max-w-sm"><DiagnosisCard view={diagnosis} /></div>}
      <time className="text-xs text-faint" dateTime={item.created_at}>{clockTime(item.created_at)}</time>
    </div>
  );
}

function AssistantMessage({ item }: { item: ChatItem }) {
  const body = item.content;
  const agronomist = item.role === "agronomist";
  return (
    <div className="flex max-w-[95%] gap-3 sm:max-w-[80%]">
      <span aria-hidden className={cn("grid size-9 shrink-0 place-items-center rounded-xl text-white",
        agronomist ? "bg-gradient-to-br from-amber-500 to-orange-500" : "bg-gradient-to-br from-brand-500 to-sky-brand")}>
        {agronomist ? <UserCog className="size-5" /> : <Sprout className="size-5" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className="mb-1 text-xs font-semibold text-muted">{agronomist ? "Agronom" : "AI agronom"}</p>
        <div className={cn("rounded-2xl rounded-tl-md border px-4 py-3 leading-relaxed",
          agronomist ? "border-amber-400/30 bg-amber-500/10" : "border-line bg-surface")}>
          {body ? <RichText text={body} /> : item.streaming && <TypingDots />}
          {item.streaming && body && <span aria-hidden className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-brand-400 align-middle" />}
          {item.status === "failed" && !item.streaming && (
            <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-600 dark:text-amber-400">
              <AlertTriangle aria-hidden className="size-3.5" /> Javob to'liq yozilmadi
            </p>
          )}
        </div>
        {item.doses && item.doses.length > 0 && !item.streaming && <DosesCard doses={item.doses} />}
        {item.sources && item.sources.length > 0 && (
          <p className="mt-1.5 flex flex-wrap gap-1.5 text-xs text-faint">
            Manba:{" "}
            {item.sources.map((s) => (
              <span key={s.id} className="rounded-md bg-surface-2 px-1.5 py-0.5 text-muted">{s.name}</span>
            ))}
          </p>
        )}
      </div>
    </div>
  );
}

function TypingDots() {
  return (
    <span role="status" aria-label="Javob yozilmoqda" className="inline-flex gap-1 py-1">
      {[0, 150, 300].map((d) => (
        <span key={d} className="size-2 animate-bounce rounded-full bg-brand-400" style={{ animationDelay: `${d}ms` }} />
      ))}
    </span>
  );
}

export function MessageBubble({ item, highlighted }: { item: ChatItem; highlighted?: boolean }) {
  return (
    <div id={`m-${item.id}`} className={cn("scroll-mt-24 rounded-2xl transition", highlighted && "animate-flash")}>
      {item.role === "user" ? <UserMessage item={item} /> : <AssistantMessage item={item} />}
    </div>
  );
}
