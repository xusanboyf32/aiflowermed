import { ArrowUp, ImagePlus, Square, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { CONTENT_MAX, IMAGE_TYPES, MAX_IMAGES, imageProblem } from "@/lib/chat";
import { cn } from "@/lib/cn";

interface Props {
  busy: boolean;
  /** true qaytarsa — yuborildi, maydon tozalanadi; false — xato (matn va rasmlar saqlanib qoladi) */
  onSend: (input: { text: string; files: File[] }) => Promise<boolean>;
  onStop: () => void;
  limitReached: boolean;
}

export function Composer({ busy, onSend, onStop, limitReached }: Props) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);

  // Oldindan ko'rish uchun vaqtinchalik manzillar — komponentdan chiqilganda xotiradan tozalanadi
  const previews = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => previews.forEach(URL.revokeObjectURL), [previews]);

  // Matn ko'payganda maydon balandligi o'sadi (6 qatorgacha)
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, [text]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    const next = [...files, ...Array.from(list)];
    const problem = imageProblem(next);
    setError(problem);
    if (!problem) setFiles(next);
    if (fileInput.current) fileInput.current.value = ""; // o'sha faylni qayta tanlash mumkin bo'lsin
  }

  const canSend = !busy && !limitReached && (text.trim().length > 0 || files.length > 0) && text.length <= CONTENT_MAX;

  async function submit() {
    if (!canSend) return;
    const ok = await onSend({ text, files });
    if (ok) {
      setText("");
      setFiles([]);
      setError(null);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter — yuborish, Shift+Enter — yangi qator. Telefonda (IME yozayotganda) tegmaymiz.
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void submit();
    }
  }

  return (
    <div className="space-y-2">
      {files.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Tanlangan rasmlar">
          {files.map((f, i) => (
            <li key={previews[i]} className="relative">
              <img src={previews[i]} alt={f.name} className="size-16 rounded-xl border border-line object-cover" />
              <button type="button" onClick={() => setFiles(files.filter((_, j) => j !== i))}
                aria-label={`${f.name} ni olib tashlash`}
                className="absolute -right-1.5 -top-1.5 grid size-5 place-items-center rounded-full bg-ink text-canvas">
                <X className="size-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}

      <div className={cn("flex items-end gap-2 rounded-2xl border bg-surface p-2 transition",
        "focus-within:border-brand-400/60 focus-within:ring-2 focus-within:ring-brand-400/15", "border-line")}>
        <input ref={fileInput} type="file" accept={IMAGE_TYPES.join(",")} multiple hidden
          onChange={(e) => addFiles(e.target.files)} data-testid="file-input" />
        <button type="button" onClick={() => fileInput.current?.click()} disabled={busy || files.length >= MAX_IMAGES}
          aria-label="Barg rasmini biriktirish" title="Barg rasmini biriktirish"
          className="grid size-10 shrink-0 place-items-center rounded-xl text-brand-400 transition hover:bg-brand-500/10 disabled:opacity-40">
          <ImagePlus className="size-5" />
        </button>
        <label htmlFor="chat-input" className="sr-only">Xabar</label>
        <textarea
          id="chat-input"
          ref={area}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          maxLength={CONTENT_MAX}
          placeholder={limitReached ? "Bugungi limit tugadi" : files.length ? "Izoh yozing (ixtiyoriy)" : "Savolingizni yozing yoki barg rasmini yuboring…"}
          disabled={limitReached}
          className="max-h-42 min-h-10 flex-1 resize-none bg-transparent px-1 py-2 text-ink outline-none placeholder:text-faint"
        />
        {busy ? (
          <button type="button" onClick={onStop} aria-label="To'xtatish" title="To'xtatish"
            className="grid size-10 shrink-0 place-items-center rounded-xl bg-surface-2 text-ink hover:bg-line">
            <Square className="size-4 fill-current" />
          </button>
        ) : (
          <button type="button" onClick={() => void submit()} disabled={!canSend} aria-label="Yuborish" title="Yuborish"
            className="grid size-10 shrink-0 place-items-center rounded-xl bg-gradient-to-r from-brand-500 to-sky-brand text-white transition hover:brightness-110 disabled:opacity-40">
            <ArrowUp className="size-5" />
          </button>
        )}
      </div>
      {text.length > CONTENT_MAX - 200 && (
        <p className="text-right text-xs text-faint">{text.length}/{CONTENT_MAX}</p>
      )}
    </div>
  );
}
