import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "@/App";
import { clearSession } from "@/lib/api";
import { USER, json, mockFetch, renderApp, token } from "@/test/utils";

import { safeRedirect } from "./guards";

afterEach(() => {
  vi.unstubAllGlobals();
  clearSession();
});

const ANON = { "POST /api/v1/auth/refresh": () => json(401, { code: "no_refresh", message: "x" }) };
const AUTHED = {
  "POST /api/v1/auth/refresh": () => json(200, token()),
  "GET /api/v1/conversations/usage": () => json(200, { limit: 30, used: 4, remaining: 26, resets_at: "2026-12-07T19:00:00Z" }),
  "GET /api/v1/notifications/unread-count": () => json(200, { count: 2 }),
};

describe("sahifa qo'riqchilari", () => {
  it("kirmagan foydalanuvchi kirish sahifasiga yuboriladi", async () => {
    mockFetch(ANON);
    renderApp(<App />, "/");
    expect(await screen.findByRole("heading", { name: "Xush kelibsiz" })).toBeInTheDocument();
  });

  it("sahifa yangilansa sessiya cookie orqali tiklanadi (qayta kirish shart emas)", async () => {
    mockFetch(AUTHED);
    renderApp(<App />, "/");
    expect(await screen.findByRole("heading", { name: `Salom, ${USER.username}!` })).toBeInTheDocument();
    expect(await screen.findByText("4/30")).toBeInTheDocument();
    expect(await screen.findByLabelText("Bildirishnomalar: 2 ta yangi")).toBeInTheDocument();
  });

  it("kirgan foydalanuvchi /kirish ga kirsa — bosh sahifaga", async () => {
    mockFetch(AUTHED);
    renderApp(<App />, "/kirish");
    expect(await screen.findByRole("heading", { name: /Salom/ })).toBeInTheDocument();
  });

  it("chiqish: logout chaqiriladi va kirish sahifasiga qaytadi", async () => {
    const f = mockFetch({ ...AUTHED, "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }) });
    renderApp(<App />, "/");
    await userEvent.click(await screen.findByRole("button", { expanded: false, name: /ali/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: /Chiqish/ }));
    expect(await screen.findByRole("heading", { name: "Xush kelibsiz" })).toBeInTheDocument();
    expect(f.count("POST /api/v1/auth/logout")).toBe(1);
  });
});

describe("safeRedirect — open redirect himoyasi", () => {
  it.each([
    ["/suhbat/1", "/suhbat/1"],
    ["//evil.com", "/"],
    ["https://evil.com", "/"],
    [undefined, "/"],
    [42, "/"],
  ])("%s → %s", (input, expected) => {
    expect(safeRedirect(input)).toBe(expected);
  });
});
