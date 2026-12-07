/**
 * Server-Sent Events o'quvchisi (fetch oqimi uchun).
 *
 * Nega EventSource emas: u faqat GET qiladi va Authorization sarlavhasini qo'sha olmaydi.
 * Bizga POST (savol matni / rasm) + Bearer token kerak — shuning uchun oqimni o'zimiz o'qiymiz.
 *
 * Format:  "event: delta\ndata: {...}\n\n". Tarmoq bo'laklari hodisa o'rtasidan kesilishi mumkin —
 * bufer to'liq hodisa ("\n\n") kelguncha yig'iladi.
 */

export interface SseEvent {
  event: string;
  data: string;
}

function parseBlock(block: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  return data.length ? { event, data: data.join("\n") } : null;
}

export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const parsed = parseBlock(buffer.slice(0, end));
        buffer = buffer.slice(end + 2);
        if (parsed) yield parsed;
      }
    }
    const tail = parseBlock(buffer.trim());
    if (tail) yield tail;
  } finally {
    reader.releaseLock();
  }
}
