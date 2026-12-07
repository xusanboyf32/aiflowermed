import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "@/App";
import { clearSession } from "@/lib/api";
import type { Message } from "@/lib/chat";
import { json, mockFetch, renderApp, sse, token } from "@/test/utils";

afterEach(() => {
  vi.unstubAllGlobals();
  clearSession();
});

const CONV = { id: "c1", title: "Barglarda dog'lar", created_at: "2026-12-07T10:00:00Z", updated_at: "2026-12-07T10:00:00Z" };
const USAGE = { limit: 30, used: 3, remaining: 27, resets_at: "2026-12-07T19:00:00Z" };

function msg(id: string, role: Message["role"], content: string, extra: Partial<Message> = {}): Message {
  return { id, role, content, status: "complete", diagnosis_id: null, created_at: "2026-12-07T10:00:00Z", ...extra };
}

function base(serverMessages: () => Message[] = () => [], extra: Record<string, unknown> = {}) {
  return {
    "POST /api/v1/auth/refresh": () => json(200, token()),
    "GET /api/v1/conversations/usage": () => json(200, USAGE),
    "GET /api/v1/notifications/unread-count": () => json(200, { count: 0 }),
    "GET /api/v1/conversations?limit=50": () => json(200, { items: [CONV], next_cursor: null }),
    "GET /api/v1/conversations/c1?limit=50": () => json(200, { ...CONV, messages: { items: serverMessages(), next_cursor: null } }),
    "POST /api/v1/conversations": () => json(201, CONV),
    ...extra,
  } as Parameters<typeof mockFetch>[0];
}

const input = () => screen.findByLabelText("Xabar");

describe("matnli savol", () => {
  it("yangi suhbat: suhbat yaratiladi, javob so'zma-so'z chiqadi, maydon tozalanadi", async () => {
    let server: Message[] = [];
    const f = mockFetch(base(() => server, {
      "POST /api/v1/conversations/c1/messages": () => {
        server = [msg("u1", "user", "Barglar sarg'aydi"), msg("a1", "assistant", "Bu azot yetishmasligi bo'lishi mumkin.")];
        return sse([
          ["start", { user_message_id: "u1", assistant_message_id: "a1" }],
          ["delta", { text: "Bu azot " }],
          ["delta", { text: "yetishmasligi bo'lishi mumkin." }],
          ["done", { message_id: "a1", sources: [{ id: "x", name: "Sog'lom barg" }] }],
        ]);
      },
    }));
    renderApp(<App />, "/chat");
    await userEvent.type(await input(), "Barglar sarg'aydi{Enter}");

    expect(await screen.findByText("Bu azot yetishmasligi bo'lishi mumkin.")).toBeInTheDocument();
    expect(screen.getByLabelText("Xabar")).toHaveValue("");
    expect(f.count("POST /api/v1/conversations")).toBe(1);
    const body = JSON.parse(String(f.calls.find((c) => c.key === "POST /api/v1/conversations/c1/messages")!.init!.body));
    expect(body).toEqual({ content: "Barglar sarg'aydi" });
    expect(await screen.findByText("Sog'lom barg")).toBeInTheDocument(); // manba
  });

  it("Shift+Enter — yangi qator, yuborilmaydi", async () => {
    const f = mockFetch(base());
    renderApp(<App />, "/chat");
    await userEvent.type(await input(), "birinchi{Shift>}{Enter}{/Shift}ikkinchi");
    expect(screen.getByLabelText("Xabar")).toHaveValue("birinchi\nikkinchi");
    expect(f.count("POST /api/v1/conversations")).toBe(0);
  });

  it("limit tugagan (429) — xabar ko'rsatiladi, yozilgan matn yo'qolmaydi", async () => {
    mockFetch(base(() => [], {
      "POST /api/v1/conversations/c1/messages": () => json(429, { code: "daily_limit", message: "Bugungi 30 ta savol tugadi." }, { "Retry-After": "3600" }),
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.type(await input(), "Savol{Enter}");
    expect(await screen.findByText("Bugungi 30 ta savol tugadi.")).toBeInTheDocument();
    expect(screen.getByLabelText("Xabar")).toHaveValue("Savol");
  });

  it("limit allaqachon tugagan — yozish maydoni o'chiq", async () => {
    mockFetch({ ...base(), "GET /api/v1/conversations/usage": () => json(200, { ...USAGE, used: 30, remaining: 0 }) });
    renderApp(<App />, "/chat/c1");
    await waitFor(() => expect(screen.getByLabelText("Xabar")).toBeDisabled());
    expect(screen.getByText(/Bugun: 30\/30/)).toBeInTheDocument();
  });

  it("LLM xatosi (error hodisasi) — foydalanuvchiga tushunarli xabar", async () => {
    mockFetch(base(() => [], {
      "POST /api/v1/conversations/c1/messages": () => sse([
        ["start", { user_message_id: "u1", assistant_message_id: "a1" }],
        ["error", { code: "overloaded", message: "AI xizmati hozir band." }],
      ]),
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.type(await input(), "Savol{Enter}");
    expect(await screen.findByText("AI xizmati hozir band.")).toBeInTheDocument();
  });
});

describe("rasm", () => {
  const leaf = () => new File([new Uint8Array(500)], "barg.jpg", { type: "image/jpeg" });

  it("rasm → tashxis kartochkasi, dozalarsiz (dori hali so'ralmagan)", async () => {
    let server: Message[] = [];
    const answer = "Bu fitoftoroz bo'lishi mumkin.";
    const f = mockFetch(base(() => server, {
      "POST /api/v1/conversations/c1/messages/image": () => {
        server = [msg("u1", "user", "📎 Rasm yuborildi", { diagnosis_id: "d1" }), msg("a1", "assistant", answer)];
        return sse([
          ["start", { user_message_id: "u1", assistant_message_id: "a1", diagnosis: {
            id: "d1", status: "diagnosed", disease_id: "tomato_late_blight", name: "Fitoftoroz",
            confidence: 0.82, message: "Tahlil tayyor.", image_urls: ["/api/v1/diagnoses/d1/images/0"] } }],
          ["delta", { text: answer }],
          ["done", { message_id: "a1", sources: [] }],
        ], 64);
      },
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.upload(await screen.findByTestId("file-input"), leaf());
    expect(screen.getByAltText("barg.jpg")).toBeInTheDocument();           // oldindan ko'rish
    await userEvent.click(screen.getByRole("button", { name: "Yuborish" }));

    expect(await screen.findByText(/Tashxis:/)).toHaveTextContent("Tashxis: Fitoftoroz");
    expect(screen.getByText("ishonch 82%")).toBeInTheDocument();
    expect(await screen.findByText("Bu fitoftoroz bo'lishi mumkin.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Dozalar" })).toBeNull();
    const form = f.calls.find((c) => c.key === "POST /api/v1/conversations/c1/messages/image")!.init!.body as FormData;
    expect(form.getAll("files")).toHaveLength(1);
    expect(form.get("content")).toBeNull();                                // izohsiz — content yuborilmaydi
  });

  it("'qanday ishlataman' → javob ostida dozalar kartochkasi (sahifa yangilansa ham qoladi)", async () => {
    const ridomil = {
      product: "Ridomil Gold MZ", active: "metalaksil-M + mankotseb", where: "ochiq dala", target: "fitoftoroz",
      per_sotix: "25 g", water: "3–5 litr", interval: "10–14 kunda", max_treatments: 4, waiting_days: 10,
      source: "https://example.org/ridomil",
    };
    let server: Message[] = [];
    mockFetch(base(() => server, {
      "POST /api/v1/conversations/c1/messages": () => {
        server = [msg("u1", "user", "Ridomilni qanday ishlataman?"),
          msg("a1", "assistant", "Kasallik boshlanganda seping.", { doses: [ridomil] })];
        return sse([
          ["start", { user_message_id: "u1", assistant_message_id: "a1" }],
          ["delta", { text: "Kasallik boshlanganda seping." }],
          ["done", { message_id: "a1", sources: [], doses: [ridomil] }],
        ]);
      },
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.type(await input(), "Ridomilni qanday ishlataman?{Enter}");

    const card = await screen.findByRole("article", { name: "Ridomil Gold MZ" });
    expect(within(card).getByText("1 sotixga (100 m²)").nextSibling).toHaveTextContent("25 g");
    expect(within(card).getByText("oxirgi ishlovdan 10 kun o'tib")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /Rasmiy yorliq/ })).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("Kasallik boshlanganda seping.").textContent).not.toContain("25 g"); // raqam matnda emas
  });

  it("model ishonmasa — kasallik nomi yo'q, 'Agronomga yuborildi'", async () => {
    let server: Message[] = [];
    mockFetch(base(() => server, {
      "POST /api/v1/conversations/c1/messages/image": () => {
        server = [msg("u1", "user", "📎 Rasm yuborildi", { diagnosis_id: "d2" }), msg("a1", "assistant", "Rasmingiz agronomga yuborildi.")];
        return sse([
        ["start", { user_message_id: "u1", assistant_message_id: "a1", diagnosis: {
          id: "d2", status: "pending_review", disease_id: null, name: null, confidence: 0.4,
          message: "agronomga yuborildi", image_urls: [] } }],
        ["done", { message_id: "a1", sources: [] }],
      ]);
      },
      "GET /api/v1/diagnoses/d2": () => json(200, { id: "d2", status: "pending_review", message: "", top: [], agronomist: null, image_urls: [] }),
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.upload(await screen.findByTestId("file-input"), leaf());
    await userEvent.click(screen.getByRole("button", { name: "Yuborish" }));
    expect(await screen.findByText("Agronomga yuborildi")).toBeInTheDocument();
    expect(screen.queryByText(/Tashxis:/)).toBeNull();
  });

  it("sifatsiz rasm (422) — qaysi rasm va nima muammo", async () => {
    mockFetch(base(() => [], {
      "POST /api/v1/conversations/c1/messages/image": () => json(422, {
        code: "image_quality", message: "Rasm sifati yetarli emas.",
        images: [{ index: 0, filename: "barg.jpg", issues: [{ code: "blurry", message: "Rasm xira." }] }],
      }),
    }));
    renderApp(<App />, "/chat/c1");
    await userEvent.upload(await screen.findByTestId("file-input"), leaf());
    await userEvent.click(screen.getByRole("button", { name: "Yuborish" }));
    expect(await screen.findByText("Rasm sifati yetarli emas.")).toBeInTheDocument();
    expect(screen.getByText("1-rasm: Rasm xira.")).toBeInTheDocument();
    expect(screen.getByAltText("barg.jpg")).toBeInTheDocument();          // rasm tanlangan holicha qoladi
  });

  it("rasm bo'lmagan fayl — serverga yuborilmaydi", async () => {
    const f = mockFetch(base());
    renderApp(<App />, "/chat/c1");
    await userEvent.upload(await screen.findByTestId("file-input"),
      new File(["x"], "hujjat.pdf", { type: "application/pdf" }), { applyAccept: false });
    expect(screen.getByText(/hujjat.pdf: faqat JPG, PNG yoki WEBP/)).toBeInTheDocument();
    expect(f.calls.some((c) => c.key.includes("/messages"))).toBe(false);
  });
});

describe("tarix va xavfsizlik", () => {
  it("agronom xabari alohida, AI matnidagi HTML ishga tushmaydi", async () => {
    mockFetch(base(() => [
      msg("u1", "user", "Salom"),
      msg("a1", "assistant", '<img src=x onerror="alert(1)">'),
      msg("g1", "agronomist", "👨‍🌾 Agronom javobi:\nXulosa — Fitoftoroz."),
    ]));
    const { container } = renderApp(<App />, "/chat/c1");
    expect(await screen.findByText(/Xulosa — Fitoftoroz/)).toBeInTheDocument();
    expect(screen.getByText("Agronom")).toBeInTheDocument();
    expect(container.querySelector('img[src="x"]')).toBeNull();
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument();
  });

  it("suhbat topilmasa (404)", async () => {
    mockFetch({ ...base(), "GET /api/v1/conversations/c1?limit=50": () => json(404, { code: "not_found", message: "x" }) });
    renderApp(<App />, "/chat/c1");
    expect(await screen.findByText("Suhbat topilmadi")).toBeInTheDocument();
  });

  it("suhbatni o'chirish — tasdiqlash so'raladi", async () => {
    const f = mockFetch({ ...base(), "DELETE /api/v1/conversations/c1": () => new Response(null, { status: 204 }) });
    renderApp(<App />, "/chat/c1");
    const nav = await screen.findAllByRole("navigation", { name: "Suhbatlar" });
    await userEvent.click(await within(nav[0]!).findByRole("button", { name: /suhbatini o'chirish/ }));
    expect(f.count("DELETE /api/v1/conversations/c1")).toBe(0);           // hali o'chirilmadi
    await userEvent.click(within(nav[0]!).getByRole("button", { name: "Ha" }));
    await waitFor(() => expect(f.count("DELETE /api/v1/conversations/c1")).toBe(1));
  });
});

describe("bildirishnomalar", () => {
  it("bosilganda o'qilgan bo'ladi va agronom javobiga o'tiladi", async () => {
    const f = mockFetch({
      ...base(() => [msg("g1", "agronomist", "👨‍🌾 Agronom javobi:\nXulosa — Fitoftoroz.")]),
      "GET /api/v1/notifications/unread-count": () => json(200, { count: 1 }),
      "GET /api/v1/notifications?limit=15": () => json(200, { unread_count: 1, items: [{
        id: "n1", kind: "agronomist_reply", text: "Agronom rasmingizga javob berdi: Fitoftoroz",
        conversation_id: "c1", message_id: "g1", created_at: "2026-12-07T10:00:00Z", read_at: null }] }),
      "POST /api/v1/notifications/n1/read": () => new Response(null, { status: 204 }),
    });
    renderApp(<App />, "/");
    await userEvent.click(await screen.findByRole("button", { name: "Bildirishnomalar: 1 ta yangi" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: /Agronom rasmingizga javob berdi/ }));
    expect(await screen.findByText(/Xulosa — Fitoftoroz/)).toBeInTheDocument();
    expect(f.count("POST /api/v1/notifications/n1/read")).toBe(1);
  });
});
