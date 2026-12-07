import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "@/App";
import { clearSession } from "@/lib/api";
import { json, mockFetch, renderApp, token } from "@/test/utils";

afterEach(() => {
  vi.unstubAllGlobals();
  clearSession();
});

const BASE = {
  "POST /api/v1/auth/refresh": () => json(401, {}),
  "GET /api/v1/conversations/usage": () => json(200, { limit: 30, used: 0, remaining: 30, resets_at: "2026-12-07T19:00:00Z" }),
  "GET /api/v1/notifications/unread-count": () => json(200, { count: 0 }),
};

async function fill(username: string, password: string) {
  await userEvent.type(await screen.findByLabelText("Login"), username);
  if (password) await userEvent.type(screen.getByLabelText("Parol"), password);
}

describe("kirish", () => {
  it("muvaffaqiyatli kirish → bosh sahifa", async () => {
    const f = mockFetch({ ...BASE, "POST /api/v1/auth/login": () => json(200, token()) });
    renderApp(<App />, "/kirish");
    await fill("  ali ", "kuchli-parol");
    await userEvent.click(screen.getByRole("button", { name: "Kirish" }));
    expect(await screen.findByRole("heading", { name: "Salom, ali!" })).toBeInTheDocument();
    const body = JSON.parse(String(f.calls.find((c) => c.key === "POST /api/v1/auth/login")!.init!.body));
    expect(body).toEqual({ username: "ali", password: "kuchli-parol" });   // bo'sh joylar olib tashlangan
  });

  it("server xatosi ko'rsatiladi va parol maydoni tozalanadi", async () => {
    mockFetch({ ...BASE, "POST /api/v1/auth/login": () => json(401, { code: "bad_credentials", message: "Login yoki parol noto'g'ri." }) });
    renderApp(<App />, "/kirish");
    await fill("ali", "notogri-parol");
    await userEvent.click(screen.getByRole("button", { name: "Kirish" }));
    expect(await screen.findByText("Login yoki parol noto'g'ri.")).toBeInTheDocument();
    expect(screen.getByLabelText("Parol")).toHaveValue("");
  });

  it("bo'sh maydonlar serverga yuborilmaydi", async () => {
    const f = mockFetch(BASE);
    renderApp(<App />, "/kirish");
    await userEvent.click(await screen.findByRole("button", { name: "Kirish" }));
    expect(screen.getByText("Parolni kiriting.")).toBeInTheDocument();
    expect(f.count("POST /api/v1/auth/login")).toBe(0);
  });

  it("parolni ko'rsatish / yashirish", async () => {
    mockFetch(BASE);
    renderApp(<App />, "/kirish");
    const input = await screen.findByLabelText("Parol");
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "current-password");
    await userEvent.click(screen.getByRole("button", { name: "Parolni ko'rsatish" }));
    expect(input).toHaveAttribute("type", "text");
  });
});

describe("ro'yxatdan o'tish", () => {
  it("qisqa parol — serverga bormasdan xato", async () => {
    const f = mockFetch(BASE);
    renderApp(<App />, "/royxat");
    await fill("ali", "123");
    await userEvent.click(screen.getByRole("button", { name: "Ro'yxatdan o'tish" }));
    expect(screen.getByText("Parol kamida 8 belgidan iborat bo'lsin.")).toBeInTheDocument();
    expect(f.count("POST /api/v1/auth/register")).toBe(0);
    expect(screen.getByLabelText("Parol")).toHaveAttribute("autocomplete", "new-password");
  });

  it("ro'yxatdan o'tgach avtomatik kiradi", async () => {
    const f = mockFetch({
      ...BASE,
      "POST /api/v1/auth/register": () => json(201, token().user),
      "POST /api/v1/auth/login": () => json(200, token()),
    });
    renderApp(<App />, "/royxat");
    await fill("ali", "kuchli-parol");
    await userEvent.click(screen.getByRole("button", { name: "Ro'yxatdan o'tish" }));
    expect(await screen.findByRole("heading", { name: "Salom, ali!" })).toBeInTheDocument();
    expect(f.count("POST /api/v1/auth/login")).toBe(1);
  });

  it("login band — server xabari", async () => {
    mockFetch({ ...BASE, "POST /api/v1/auth/register": () => json(409, { code: "username_taken", message: "Bu login band." }) });
    renderApp(<App />, "/royxat");
    await fill("ali", "kuchli-parol");
    await userEvent.click(screen.getByRole("button", { name: "Ro'yxatdan o'tish" }));
    expect(await screen.findByText("Bu login band.")).toBeInTheDocument();
  });
});
