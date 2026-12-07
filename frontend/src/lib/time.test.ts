import { describe, expect, it } from "vitest";

import { clockTime, dayMonth, relativeTime } from "./time";

const NOW = new Date(2026, 11, 7, 15, 0).getTime();
const ago = (ms: number) => new Date(NOW - ms).toISOString();

describe("vaqt", () => {
  it.each([
    [30_000, "hozir"],
    [5 * 60_000, "5 daqiqa oldin"],
    [3 * 3_600_000, "3 soat oldin"],
    [30 * 3_600_000, "kecha"],
  ])("%i ms oldin → %s", (ms, text) => expect(relativeTime(ago(ms), NOW)).toBe(text));

  it("eski sana — o'zbekcha oy nomi (brauzerning 'M12' xatosi yo'q)", () => {
    expect(relativeTime(new Date(2026, 11, 3, 9).toISOString(), NOW)).toBe("3-dekabr");
    expect(dayMonth(new Date(2025, 0, 15).toISOString(), new Date(NOW))).toBe("15-yanvar, 2025");
  });

  it("soat", () => expect(clockTime(new Date(2026, 11, 7, 9, 5).toISOString())).toBe("09:05"));
});
