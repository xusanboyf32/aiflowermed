import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Dose } from "@/lib/chat";

import { DosesCard, doseRows } from "./DosesCard";

const dose = (over: Partial<Dose> = {}): Dose => ({
  product: "Xom", active: "mis xlorokisi", where: "issiqxona", target: "fitoftoroz",
  per_10l: "40 g", source: "https://example.org/xom", ...over,
});

describe("DosesCard", () => {
  it("faqat bor maydonlar qator bo'ladi", () => {
    expect(doseRows(dose({ interval: "7–10 kunda", waiting_days: 5 }))).toEqual([
      ["10 litr suvga", "40 g"], ["Takrorlash", "7–10 kunda"], ["Hosil yig'ish", "oxirgi ishlovdan 5 kun o'tib"],
    ]);
  });

  it("kutish muddati noma'lum — yorliqqa yo'naltiradi; dozasiz yozuvda — yo'q", () => {
    expect(doseRows(dose()).at(-1)).toEqual(["Hosil yig'ish", "kutish muddatini yorliqdan o'qing"]);
    expect(doseRows(dose({ per_10l: null, warning: "Faqat urug'lik uchun" }))).toEqual([]);
  });

  it("ogohlantirish ko'rinadi; https bo'lmagan manba havola bo'lmaydi", () => {
    render(<DosesCard doses={[dose({ warning: "Faqat urug'lik uchun", source: "javascript:alert(1)" })]} />);
    expect(screen.getByText("Faqat urug'lik uchun")).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
