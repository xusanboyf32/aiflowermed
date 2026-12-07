import { describe, expect, it } from "vitest";

import { cn } from "./cn";

describe("cn", () => {
  it("zid ranglarda oxirgisi qoladi (o'zimizning rang nomlari bilan ham)", () => {
    expect(cn("text-muted", "text-amber-400")).toBe("text-amber-400");
    expect(cn("bg-surface-2", "bg-brand-500")).toBe("bg-brand-500");
  });
  it("shartli klasslar", () => {
    const hidden = Math.random() > 2;
    expect(cn("a", hidden && "b", { c: true })).toBe("a c");
  });
});
