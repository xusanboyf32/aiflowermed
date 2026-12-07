/**
 * Chat: suhbatlar ro'yxati + xabarlar + yozish maydoni.
 *
 * Holat qayerda:
 *  - server ma'lumoti (suhbat, xabarlar) — react-query keshida;
 *  - javob yozilayotgan payt — lokal holatda (items): har "delta" kelganda matn qo'shiladi.
 *    Oqim tugagach kesh yangilanadi va lokal holat server bilan tenglashadi.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Menu, Sprout, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { fromStream } from "@/components/chat/DiagnosisCard";
import { Composer } from "@/components/chat/Composer";
import { ConversationList } from "@/components/chat/ConversationList";
import { MessageBubble, type ChatItem } from "@/components/chat/MessageBubble";
import { Spinner } from "@/components/ui/Spinner";
import { ApiError, api } from "@/lib/api";
import { chatApi, sendMessage, type Message, type Source } from "@/lib/chat";
import type { Usage } from "@/lib/types";

const PHOTO_PLACEHOLDER = "📎 Rasm yuborildi";
const SUGGESTIONS = [
  "Pomidor barglari sarg'ayib, qora dog'lar paydo bo'ldi. Nima qilay?",
  "Fitoftorozning oldini qanday olaman?",
  "Issiqxonada pomidorni qanchada sug'orish kerak?",
];

interface Banner {
  kind: "error" | "warning";
  text: string;
  details?: string[];
}

/** Sifatsiz rasm xatosi: qaysi rasm va nima muammo */
function qualityDetails(err: ApiError): string[] | undefined {
  if (err.code !== "image_quality" || !Array.isArray(err.details)) return undefined;
  return (err.details as { index: number; issues: { message: string }[] }[])
    .map((im) => `${im.index + 1}-rasm: ${im.issues.map((x) => x.message).join(" ")}`);
}

export function ChatPage() {
  const { id: routeId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  // Javob yozilayotgan (va server bilan tenglashguncha) payt — lokal nusxa. Qaysi suhbatniki ekani ham saqlanadi:
  // foydalanuvchi boshqa suhbatga o'tsa, unga begona xabarlar ko'rinmaydi.
  const [live, setLive] = useState<{ conversationId: string | undefined; items: ChatItem[] } | null>(null);
  const [older, setOlder] = useState<{ conversationId: string; items: Message[]; cursor: string | null } | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [banner, setBanner] = useState<(Banner & { route: string }) | null>(null);
  const [drawer, setDrawer] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const [sources, setSources] = useState<Record<string, Source[]>>({}); // manbalar bazada saqlanmaydi — sahifa davomida
  const scroller = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const route = routeId ?? "new";

  const detail = useQuery({
    queryKey: ["conversation", routeId],
    queryFn: ({ signal }) => chatApi.detail(routeId!, signal),
    enabled: Boolean(routeId),
    refetchInterval: 30_000, // agronom javobi kelgan bo'lsa — ko'rinsin
  });
  const usage = useQuery({ queryKey: ["usage"], queryFn: ({ signal }) => api<Usage>("/conversations/usage", { signal }) });
  const limitReached = usage.data ? usage.data.remaining <= 0 : false;

  // Ekrandagi xabarlar HISOBLANADI (effekt orqali nusxalanmaydi): lokal nusxa bo'lsa — u, aks holda server
  const serverItems: ChatItem[] = routeId && detail.data
    ? detail.data.messages.items.map((m) => ({ ...m, sources: sources[m.id] }))
    : [];
  const items = live && live.conversationId === routeId ? live.items : serverItems;
  const olderHere = older?.conversationId === routeId ? older : null;
  const olderCursor = olderHere ? olderHere.cursor : detail.data?.messages.next_cursor ?? null;
  const shown = [...(olderHere?.items ?? []).filter((m) => !items.some((x) => x.id === m.id)), ...items];
  const shownBanner = banner?.route === route ? banner : null;

  useEffect(() => {
    stickToBottom.current = true;
  }, [routeId]);

  // Pastga avtomatik aylantirish — faqat foydalanuvchi o'zi tepaga chiqmagan bo'lsa
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight;
  }, [shown.length, items]);

  // Bildirishnomadan kelinsa (#m-<id>) — o'sha xabarga aylantiriladi; ajratish CSS animatsiyasi bilan (4 soniya)
  const highlight = location.hash.startsWith("#m-") ? location.hash.slice(3) : null;
  const highlightReady = Boolean(highlight && shown.some((m) => m.id === highlight));
  useEffect(() => {
    if (!highlight || !highlightReady) return;
    stickToBottom.current = false;
    document.getElementById(`m-${highlight}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [highlight, highlightReady]);

  useEffect(() => () => abortRef.current?.abort(), []); // sahifadan chiqilsa — oqim to'xtaydi

  const update = (fn: (list: ChatItem[]) => ChatItem[]) =>
    setLive((l) => (l ? { ...l, items: fn(l.items) } : l));
  const patch = (id: string, change: Partial<ChatItem>) =>
    update((list) => list.map((m) => (m.id === id ? { ...m, ...change } : m)));

  async function send(input: { text: string; files: File[] }): Promise<boolean> {
    setBanner(null);
    let conversationId = routeId;
    try {
      if (!conversationId) {
        const created = await chatApi.create();
        conversationId = created.id;
        navigate(`/chat/${created.id}`, { replace: true });
      }
    } catch (err) {
      setBanner({ route, kind: "error", text: err instanceof ApiError ? err.message : "Suhbat ochilmadi." });
      return false;
    }

    const now = new Date().toISOString();
    const userId = `local-u-${Date.now()}`;
    const botId = `local-a-${Date.now()}`;
    const localImages = input.files.map((f) => URL.createObjectURL(f));
    const targetId = conversationId;
    stickToBottom.current = true;
    setStreaming(true);
    setLive({ conversationId: targetId, items: [
      ...items,
      { id: userId, role: "user", content: input.text.trim() || PHOTO_PLACEHOLDER, status: "complete",
        diagnosis_id: null, created_at: now, localImages },
      { id: botId, role: "assistant", content: "", status: "streaming", diagnosis_id: null, created_at: now, streaming: true },
    ] });

    const controller = new AbortController();
    abortRef.current = controller;
    let started = false;
    let assistantId = botId;
    let text = "";
    let resolveAccepted: (ok: boolean) => void = () => {};
    const accepted = new Promise<boolean>((r) => (resolveAccepted = r));

    void (async () => {
      try {
        for await (const ev of sendMessage(conversationId, input, controller.signal)) {
          if (ev.type === "start") {
            started = true;
            resolveAccepted(true); // yozish maydoni tozalansin
            assistantId = ev.assistantMessageId;
            const diagnosis = ev.diagnosis ? fromStream(ev.diagnosis) : undefined;
            if (ev.diagnosis && diagnosis) queryClient.setQueryData(["diagnosis", ev.diagnosis.id], diagnosis);
            update((list) => list.map((m) =>
              m.id === userId ? { ...m, id: ev.userMessageId, diagnosis_id: ev.diagnosis?.id ?? null, diagnosis }
                : m.id === botId ? { ...m, id: ev.assistantMessageId } : m));
          } else if (ev.type === "delta") {
            text += ev.text;
            patch(assistantId, { content: text });
          } else if (ev.type === "done") {
            setSources((all) => ({ ...all, [ev.messageId]: ev.sources }));
            patch(assistantId, { status: "complete", streaming: false, sources: ev.sources, doses: ev.doses });
          } else {
            patch(assistantId, { status: "failed", streaming: false });
            setBanner({ route: targetId, kind: "error", text: ev.message });
          }
        }
      } catch (err) {
        const aborted = err instanceof DOMException && err.name === "AbortError";
        if (!started) {
          // Oqim boshlanmadi (limit, sifatsiz rasm...) — yuborilgan deb ko'rsatgan xabarlarni qaytaramiz
          update((list) => list.filter((m) => m.id !== userId && m.id !== botId));
          if (err instanceof ApiError) {
            setBanner({ route: targetId, kind: err.status === 429 || err.code === "image_quality" ? "warning" : "error",
              text: err.message, details: qualityDetails(err) });
          } else if (!aborted) {
            setBanner({ route: targetId, kind: "error", text: "Javob olishda xatolik. Qayta urinib ko'ring." });
          }
        } else {
          patch(assistantId, { status: "failed", streaming: false });
          if (!aborted) setBanner({ route: targetId, kind: "error", text: "Aloqa uzildi. Javob to'liq kelmadi." });
        }
      } finally {
        resolveAccepted(started);
        setStreaming(false);
        abortRef.current = null;
        void queryClient.invalidateQueries({ queryKey: ["conversations"] });
        void queryClient.invalidateQueries({ queryKey: ["usage"] });
        // Server holati yangilangach lokal nusxa tashlanadi (miltillamasligi uchun — avval refetch, keyin almashtirish)
        await queryClient.refetchQueries({ queryKey: ["conversation", targetId] });
        if (started) setLive((l) => (l?.conversationId === targetId ? null : l));
        localImages.forEach(URL.revokeObjectURL);
      }
    })();
    return accepted;
  }

  async function loadOlder() {
    if (!routeId || !olderCursor) return;
    stickToBottom.current = false;
    const page = await chatApi.older(routeId, olderCursor);
    setOlder({ conversationId: routeId, items: [...page.items, ...(olderHere?.items ?? [])], cursor: page.next_cursor });
  }
  const notFound = detail.error instanceof ApiError && detail.error.status === 404;

  return (
    <div className="-mx-4 -my-8 flex h-[calc(100dvh-4.3rem)] sm:-mx-6">
      {/* Suhbatlar: kompyuterda doim chapda, telefonda — tortma (drawer) */}
      <aside className="hidden w-72 shrink-0 border-r border-line p-4 lg:block">
        <ConversationList />
      </aside>
      {drawer && (
        <div className="fixed inset-0 z-30 lg:hidden" role="dialog" aria-modal="true" aria-label="Suhbatlar">
          <button className="absolute inset-0 bg-black/50" aria-label="Yopish" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 w-80 max-w-[85%] bg-canvas p-4 shadow-2xl">
            <button onClick={() => setDrawer(false)} aria-label="Yopish" className="mb-3 ml-auto block text-muted"><X className="size-5" /></button>
            <ConversationList onNavigate={() => setDrawer(false)} />
          </div>
        </div>
      )}

      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-line px-4 py-2 lg:hidden">
          <button onClick={() => setDrawer(true)} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-muted hover:bg-surface-2">
            <Menu aria-hidden className="size-4" /> Suhbatlar
          </button>
          <span className="truncate text-sm font-medium">{detail.data?.title}</span>
        </div>

        <div ref={scroller} onScroll={(e) => {
          const el = e.currentTarget;
          stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }} className="flex-1 overflow-y-auto px-4 py-6 sm:px-8" aria-live="polite">
          <div className="mx-auto max-w-3xl space-y-6">
            {notFound ? (
              <div className="py-24 text-center">
                <p className="text-lg font-semibold">Suhbat topilmadi</p>
                <p className="mt-1 text-muted">U o'chirilgan bo'lishi mumkin.</p>
                <Link to="/chat" className="mt-4 inline-block font-semibold text-brand-400 hover:underline">Yangi suhbat ochish</Link>
              </div>
            ) : routeId && detail.isPending && !streaming ? (
              <div className="grid place-items-center py-24"><Spinner className="size-7 text-brand-400" /></div>
            ) : shown.length === 0 ? (
              <EmptyState onPick={(text) => void send({ text, files: [] })} disabled={streaming || limitReached} />
            ) : (
              <>
                {olderCursor && (
                  <button onClick={() => void loadOlder()} className="mx-auto block rounded-lg px-3 py-1 text-sm text-muted hover:bg-surface-2">
                    Eskiroq xabarlarni ko'rsatish
                  </button>
                )}
                {shown.map((m) => <MessageBubble key={m.id} item={m} highlighted={highlight === m.id} />)}
              </>
            )}
          </div>
        </div>

        <div className="border-t border-line bg-canvas/80 px-4 py-3 backdrop-blur sm:px-8">
          <div className="mx-auto max-w-3xl space-y-2">
            {shownBanner && (
              <div role="alert" className={shownBanner.kind === "warning"
                ? "rounded-xl border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-800 dark:text-amber-200"
                : "rounded-xl border border-red-400/30 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300"}>
                <p>{shownBanner.text}</p>
                {shownBanner.details && <ul className="mt-1 list-disc pl-5">{shownBanner.details.map((d) => <li key={d}>{d}</li>)}</ul>}
              </div>
            )}
            <Composer busy={streaming} onSend={send} onStop={() => abortRef.current?.abort()} limitReached={limitReached} />
            <p className="text-center text-xs text-faint">
              {usage.data && <>Bugun: {usage.data.used}/{usage.data.limit} savol · </>}
              AI xato qilishi mumkin — preparatni yorliqqa qarab qo'llang
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

function EmptyState({ onPick, disabled }: { onPick: (text: string) => void; disabled: boolean }) {
  return (
    <div className="py-10 text-center sm:py-16">
      <span className="mx-auto grid size-16 place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-sky-brand text-white shadow-xl shadow-brand-500/25">
        <Sprout aria-hidden className="size-8" />
      </span>
      <h1 className="mt-5 text-3xl font-bold tracking-tight">AI agronom bilan suhbat</h1>
      <p className="mx-auto mt-2 max-w-md text-muted">
        Kasal barg rasmini <Camera aria-hidden className="inline size-4 text-brand-400" /> yuboring yoki ekiningiz haqida savol bering.
      </p>
      <ul className="mx-auto mt-8 grid max-w-2xl gap-3 sm:grid-cols-3">
        {SUGGESTIONS.map((s) => (
          <li key={s}>
            <button disabled={disabled} onClick={() => onPick(s)}
              className="card h-full w-full p-4 text-left text-sm text-muted transition hover:border-brand-400/40 hover:text-ink disabled:opacity-50">
              {s}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
