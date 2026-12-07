import { describe, expect, it } from "vitest";

import { readSse, type SseEvent } from "./sse";

function streamOf(...chunks: string[]): ReadableStream<Uint8Array> {
  const enc = new TextEncoder();
  return new ReadableStream({
    start(c) {
      chunks.forEach((x) => c.enqueue(enc.encode(x)));
      c.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>): Promise<SseEvent[]> {
  const out: SseEvent[] = [];
  for await (const e of readSse(stream)) out.push(e);
  return out;
}

describe("readSse", () => {
  it("hodisa o'rtasidan kesilgan bo'laklar to'g'ri yig'iladi", async () => {
    const events = await collect(streamOf("event: del", "ta\ndata: {\"text\":\"Sa", "lom\"}\n", "\nevent: done\ndata: {}\n\n"));
    expect(events).toEqual([{ event: "delta", data: '{"text":"Salom"}' }, { event: "done", data: "{}" }]);
  });

  it("bitta bo'lakda bir nechta hodisa", async () => {
    const events = await collect(streamOf("event: a\ndata: 1\n\nevent: b\ndata: 2\n\n"));
    expect(events.map((e) => e.event)).toEqual(["a", "b"]);
  });

  it("CRLF qator oxirlari ham ishlaydi", async () => {
    expect(await collect(streamOf("event: x\r\ndata: 1\r\n\r\n"))).toEqual([{ event: "x", data: "1" }]);
  });

  it("oxirida \\n\\n bo'lmasa ham oxirgi hodisa yo'qolmaydi", async () => {
    expect(await collect(streamOf("event: done\ndata: {}"))).toEqual([{ event: "done", data: "{}" }]);
  });

  it("o'zbekcha harflar (ko'p baytli) bo'lak chegarasida buzilmaydi", async () => {
    const bytes = new TextEncoder().encode("event: d\ndata: o‘g‘it\n\n");
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        for (const b of bytes) c.enqueue(new Uint8Array([b])); // har bayt alohida
        c.close();
      },
    });
    expect((await collect(stream))[0]!.data).toBe("o‘g‘it");
  });
});
