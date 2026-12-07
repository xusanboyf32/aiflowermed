/** Chat API: suhbatlar, xabarlar, javob oqimi (SSE). */

import { ApiError, api, apiFetch } from "./api";
import { readSse } from "./sse";

export type Role = "user" | "assistant" | "agronomist";
export type MessageStatus = "complete" | "streaming" | "failed";

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  role: Role;
  content: string;
  status: MessageStatus;
  diagnosis_id: string | null;
  /** Rasmiy dozalar — javob ostida alohida kartochka (faqat "qancha / qanday ishlataman" so'ralganda) */
  doses?: Dose[] | null;
  created_at: string;
}

/** Bitta preparatning rasmiy me'yori (backend kartochkasidan, o'zgarishsiz) */
export interface Dose {
  product: string;
  active: string;
  where: string;
  target: string;
  per_10l?: string | null;
  per_sotix?: string | null;
  water?: string | null;
  per_ha?: string | null;
  interval?: string | null;
  max_treatments?: number | null;
  waiting_days?: number | null;
  warning?: string | null;
  source: string;
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: Page<Message>;
}

/** SSE "start" ichidagi tashxis (rasm yuborilganda) */
export interface StreamDiagnosis {
  id: string;
  status: "diagnosed" | "pending_review" | "reviewed";
  disease_id: string | null;
  name: string | null;
  confidence: number;
  message: string;
  image_urls: string[];
}

export interface Source {
  id: string;
  name: string;
}

export type StreamEvent =
  | { type: "start"; userMessageId: string; assistantMessageId: string; diagnosis?: StreamDiagnosis }
  | { type: "delta"; text: string }
  | { type: "done"; messageId: string; sources: Source[]; doses: Dose[] }
  | { type: "error"; code: string; message: string };

export const CONTENT_MAX = 2000;
export const MAX_IMAGES = 5;
export const MAX_IMAGE_MB = 10;
export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

// ───────────────────────── so'rovlar ─────────────────────────

export const chatApi = {
  list: (signal?: AbortSignal) => api<Page<Conversation>>("/conversations?limit=50", { signal }),
  detail: (id: string, signal?: AbortSignal) => api<ConversationDetail>(`/conversations/${id}?limit=50`, { signal }),
  older: (id: string, cursor: string) =>
    api<Page<Message>>(`/conversations/${id}/messages?limit=50&cursor=${encodeURIComponent(cursor)}`),
  create: () => api<Conversation>("/conversations", { method: "POST", json: {} }),
  remove: (id: string) => api<void>(`/conversations/${id}`, { method: "DELETE" }),
};

/** Rasmlarni yuborishdan oldin tekshirish (backend ham tekshiradi — bu tez javob uchun) */
export function imageProblem(files: File[]): string | null {
  if (files.length > MAX_IMAGES) return `Ko'pi bilan ${MAX_IMAGES} ta rasm yuboring.`;
  for (const f of files) {
    if (!IMAGE_TYPES.includes(f.type)) return `${f.name}: faqat JPG, PNG yoki WEBP rasm yuboring.`;
    if (f.size > MAX_IMAGE_MB * 1024 * 1024) return `${f.name}: rasm ${MAX_IMAGE_MB} MB dan katta.`;
  }
  return null;
}

function parseEvent(event: string, data: string): StreamEvent | null {
  const d = JSON.parse(data) as Record<string, unknown>;
  switch (event) {
    case "start":
      return {
        type: "start",
        userMessageId: String(d.user_message_id),
        assistantMessageId: String(d.assistant_message_id),
        diagnosis: d.diagnosis as StreamDiagnosis | undefined,
      };
    case "delta":
      return { type: "delta", text: String(d.text ?? "") };
    case "done":
      return {
        type: "done",
        messageId: String(d.message_id),
        sources: (d.sources as Source[] | undefined) ?? [],
        doses: (d.doses as Dose[] | undefined) ?? [],
      };
    case "error":
      return { type: "error", code: String(d.code), message: String(d.message) };
    default:
      return null; // noma'lum hodisa — e'tiborsiz (backend kelajakda yangi tur qo'shsa ham buzilmaydi)
  }
}

/**
 * Savol (yoki rasm + izoh) yuboradi va javob hodisalarini birma-bir qaytaradi.
 * Oqim boshlanishidan OLDINGI xatolar (limit, sifatsiz rasm, ruxsat) — ApiError bo'lib otiladi.
 */
export async function* sendMessage(
  conversationId: string,
  input: { text: string; files: File[] },
  signal: AbortSignal,
): AsyncGenerator<StreamEvent> {
  let res: Response;
  if (input.files.length) {
    const form = new FormData();
    input.files.forEach((f) => form.append("files", f, f.name));
    if (input.text.trim()) form.append("content", input.text.trim());
    res = await apiFetch(`/conversations/${conversationId}/messages/image`, { method: "POST", form, signal });
  } else {
    res = await apiFetch(`/conversations/${conversationId}/messages`, {
      method: "POST", json: { content: input.text.trim() }, signal,
    });
  }
  if (!res.body) throw new ApiError(0, "network", "Javob oqimi kelmadi.");
  for await (const { event, data } of readSse(res.body)) {
    const parsed = parseEvent(event, data);
    if (parsed) yield parsed;
  }
}
