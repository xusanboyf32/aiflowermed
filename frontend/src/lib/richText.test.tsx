import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RichText } from "./richText";

describe("RichText — XSS himoyasi", () => {
  it("HTML matn sifatida ko'rinadi, ishga tushmaydi", () => {
    const { container } = render(<RichText text={'<img src=x onerror="alert(1)"> <script>alert(2)</script>'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<script>alert(2)</script>");
  });

  it("**qalin** va ro'yxatlar", () => {
    const { container } = render(<RichText text={"**Fitoftoroz** xavfli.\n\n- birinchi\n- ikkinchi\n\n1. a\n2. b"} />);
    expect(container.querySelector("strong")?.textContent).toBe("Fitoftoroz");
    expect(container.querySelectorAll("ul li")).toHaveLength(2);
    expect(container.querySelectorAll("ol li")).toHaveLength(2);
  });
});

describe("toBlocks", () => {
  it("sarlavha + ro'yxat bitta blokda — paragraf va ro'yxatga ajraladi", async () => {
    const { toBlocks } = await import("./richText");
    expect(toBlocks("O'zingiz tekshiring:\n- birinchi\n- ikkinchi\nOxirgi gap.")).toEqual([
      { kind: "p", lines: ["O'zingiz tekshiring:"] },
      { kind: "ul", items: ["birinchi", "ikkinchi"] },
      { kind: "p", lines: ["Oxirgi gap."] },
    ]);
  });
});

describe("jadval", () => {
  it("markdown jadval <table> bo'lib chiziladi, ajratgich qatori ko'rinmaydi", () => {
    const text = "Preparatlar:\n| Preparat | Guruh |\n|---|---|\n| **Ridomil Gold MZ** | Tizimli |\n| Xom | Kontakt |\nOxiri.";
    const { container } = render(<RichText text={text} />);
    expect([...container.querySelectorAll("th")].map((th) => th.textContent)).toEqual(["Preparat", "Guruh"]);
    expect(container.querySelectorAll("tbody tr")).toHaveLength(2);
    expect(container.querySelector("tbody strong")?.textContent).toBe("Ridomil Gold MZ");
    expect(container.textContent).not.toContain("---");
    expect(container.textContent).toContain("Oxiri.");
  });

  it("### sarlavha — belgisiz", () => {
    const { container } = render(<RichText text={"### Umumiy tavsiyalar\nMatn"} />);
    expect(container.textContent).not.toContain("#");
  });
});
