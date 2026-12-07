import { describe, expect, it } from "vitest";

import { imageProblem } from "./chat";

const img = (name: string, type = "image/jpeg", size = 1000) => new File([new Uint8Array(size)], name, { type });

describe("imageProblem", () => {
  it("to'g'ri rasmlar", () => expect(imageProblem([img("a.jpg"), img("b.png", "image/png")])).toBeNull());
  it("5 tadan ko'p", () => expect(imageProblem(Array.from({ length: 6 }, (_, i) => img(`${i}.jpg`)))).toMatch(/5 ta/));
  it("rasm emas", () => expect(imageProblem([img("hujjat.pdf", "application/pdf")])).toMatch(/hujjat.pdf/));
  it("juda katta", () => expect(imageProblem([img("katta.jpg", "image/jpeg", 11 * 1024 * 1024)])).toMatch(/10 MB/));
});
