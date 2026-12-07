/**
 * AI javobini XAVFSIZ ko'rsatish.
 *
 * LLM matnida **qalin**, "- ro'yxat", "1. qadam" bo'lishi mumkin. Biz uni HTML sifatida EMAS
 * (dangerouslySetInnerHTML — XSS), React elementlari orqali chizamiz: "<script>" kelsa ham —
 * u shunchaki matn bo'lib ko'rinadi.
 */

import type { ReactNode } from "react";

/** **qalin** → <strong>. Boshqa hech narsa talqin qilinmaydi. */
export function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4
      ? <strong key={i} className="font-semibold text-ink">{part.slice(2, -2)}</strong>
      : part,
  );
}

const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;

const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_DIVIDER = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const HEADING = /^\s*#{1,4}\s+/;

type Block =
  | { kind: "p"; lines: string[] }
  | { kind: "h"; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] };

/** "| a | b |" → ["a", "b"] */
export function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

/** Qatorlarni bloklarga ajratadi: ketma-ket ro'yxat qatorlari — bitta ro'yxat, qolganlari — paragraf.
 *  "O'zingiz tekshiring:\n- a\n- b" → paragraf + ro'yxat (LLM odatda shunday yozadi) */
export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const chunk of text.split(/\n{2,}/)) {
    for (const line of chunk.split("\n")) {
      if (!line.trim()) continue;
      const last = blocks.at(-1);
      if (TABLE_ROW.test(line)) {
        // Jadval: birinchi qator — sarlavha, "|---|" — ajratgich (o'tkazib yuboriladi)
        if (TABLE_DIVIDER.test(line)) continue;
        if (last?.kind === "table") last.rows.push(cells(line));
        else blocks.push({ kind: "table", head: cells(line), rows: [] });
      } else if (HEADING.test(line)) {
        blocks.push({ kind: "h", text: line.replace(HEADING, "") });
      } else if (BULLET.test(line)) {
        const kind = /^\s*\d/.test(line) ? "ol" : "ul";
        const item = line.replace(BULLET, "");
        if (last && last.kind === kind) last.items.push(item);
        else blocks.push({ kind, items: [item] });
      } else if (last?.kind === "p") {
        last.lines.push(line);
      } else {
        blocks.push({ kind: "p", lines: [line] });
      }
    }
    blocks.push({ kind: "p", lines: [] }); // paragraflar orasidagi chegara
  }
  return blocks.filter((b) => b.kind !== "p" || b.lines.length > 0);
}

/** Jadval: telefonda sig'masa — o'zi ichida yonga suriladi (sahifa emas) */
function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-line">
      <table className="w-full border-collapse text-left text-sm">
        <thead className="bg-surface-2">
          <tr>{head.map((h, j) => <th key={j} scope="col" className="px-3 py-2 font-semibold text-ink">{inline(h)}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((r, k) => (
            <tr key={k}>
              {head.map((_, j) => <td key={j} className="px-3 py-2 align-top text-muted">{inline(r[j] ?? "")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Paragraflar, sarlavhalar, ro'yxatlar, jadvallar */
export function RichText({ text }: { text: string }) {
  return (
    <div className="space-y-3">
      {toBlocks(text).map((b, i) => {
        if (b.kind === "p") return <p key={i} className="whitespace-pre-wrap">{inline(b.lines.join("\n"))}</p>;
        if (b.kind === "h") return <p key={i} className="font-sans font-semibold text-ink">{inline(b.text)}</p>;
        if (b.kind === "table") return <Table key={i} head={b.head} rows={b.rows} />;
        const items = b.items.map((item, j) => <li key={j}>{inline(item)}</li>);
        return b.kind === "ol"
          ? <ol key={i} className="list-decimal space-y-1 pl-5 marker:text-brand-400">{items}</ol>
          : <ul key={i} className="list-disc space-y-1 pl-5 marker:text-brand-400">{items}</ul>;
      })}
    </div>
  );
}
