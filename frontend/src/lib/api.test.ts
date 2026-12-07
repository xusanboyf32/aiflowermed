import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { json, mockFetch, token } from "@/test/utils";

import { ApiError, api, clearSession, getAccessToken, refreshAccessToken, setSession } from "./api";

const ME = "GET /api/v1/auth/me";
const REFRESH = "POST /api/v1/auth/refresh";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  clearSession();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("token xotirada", () => {
  it("access token localStorage'ga yozilmaydi", () => {
    setSession(token("maxfiy"));
    expect(getAccessToken()).toBe("maxfiy");
    expect(JSON.stringify(localStorage)).not.toContain("maxfiy");
  });

  it("so'rovga Bearer token qo'shiladi", async () => {
    setSession(token("abc"));
    const f = mockFetch({ [ME]: () => json(200, { ok: true }) });
    await api(ME.split(" ")[1]!.replace("/api/v1", ""));
    expect((f.calls[0]!.init!.headers as Record<string, string>).Authorization).toBe("Bearer abc");
  });

  it("tokensiz so'rovlarda (auth:false) Authorization yo'q", async () => {
    setSession(token("abc"));
    const f = mockFetch({ "POST /api/v1/auth/login": () => json(200, token()) });
    await api("/auth/login", { method: "POST", json: {}, auth: false });
    expect((f.calls[0]!.init!.headers as Record<string, string>).Authorization).toBeUndefined();
  });
});

describe("401 → refresh → qayta urinish", () => {
  it("muddati o'tgan token yangilanadi va so'rov qayta yuboriladi", async () => {
    setSession(token("eski"));
    const f = mockFetch({
      [ME]: [() => json(401, { code: "token_expired", message: "x" }), () => json(200, { id: 1 })],
      [REFRESH]: () => json(200, token("yangi")),
    });
    await expect(api("/auth/me")).resolves.toEqual({ id: 1 });
    expect(getAccessToken()).toBe("yangi");
    expect((f.calls.at(-1)!.init!.headers as Record<string, string>).Authorization).toBe("Bearer yangi");
  });

  it("bir vaqtda 3 ta so'rov 401 olsa ham refresh BIR marta (token aylanishi buzilmaydi)", async () => {
    setSession(token("eski"));
    let n = 0;
    const f = mockFetch({
      [ME]: () => (n++ < 3 ? json(401, {}) : json(200, { ok: true })),
      [REFRESH]: () => json(200, token("yangi")),
    });
    await Promise.all([api("/auth/me"), api("/auth/me"), api("/auth/me")]);
    expect(f.count(REFRESH)).toBe(1);
  });

  it("refresh ham rad etilsa — session_expired, token o'chiriladi", async () => {
    setSession(token("eski"));
    mockFetch({ [ME]: () => json(401, {}), [REFRESH]: () => json(401, { code: "invalid_refresh", message: "x" }) });
    await expect(api("/auth/me")).rejects.toMatchObject({ status: 401, code: "session_expired" });
    expect(getAccessToken()).toBeNull();
  });

  it("muddati tugashidan 1 daqiqa oldin token o'zi yangilanadi", async () => {
    const f = mockFetch({ [REFRESH]: () => json(200, token("yangi")) });
    setSession({ ...token("eski"), expires_in: 900 });
    await vi.advanceTimersByTimeAsync(839_000);
    expect(f.count(REFRESH)).toBe(0);
    await vi.advanceTimersByTimeAsync(2_000);
    expect(f.count(REFRESH)).toBe(1);
  });

  it("refresh vaqtida tarmoq yo'q — sessiya o'chirilmaydi", async () => {
    setSession(token("eski"));
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(refreshAccessToken()).resolves.toBeNull();
    expect(getAccessToken()).toBe("eski");
  });
});

describe("xatolar", () => {
  it("backend {code, message} → ApiError", async () => {
    mockFetch({ [ME]: () => json(404, { code: "not_found", message: "Topilmadi" }) });
    const err = await api("/auth/me", { auth: false }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 404, code: "not_found", message: "Topilmadi" });
  });

  it("429 — Retry-After o'qiladi", async () => {
    mockFetch({ [ME]: () => json(429, { code: "daily_limit", message: "Limit" }, { "Retry-After": "120" }) });
    await expect(api("/auth/me", { auth: false })).rejects.toMatchObject({ code: "daily_limit", retryAfter: 120 });
  });

  it("JSON bo'lmagan xato javobi ham tushunarli xabarga aylanadi", async () => {
    mockFetch({ [ME]: () => new Response("<html>502</html>", { status: 502 }) });
    await expect(api("/auth/me", { auth: false })).rejects.toMatchObject({ status: 502, code: "error" });
  });

  it("tarmoq yo'q — o'zbekcha xabar", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api("/auth/me", { auth: false })).rejects.toMatchObject({ code: "network", status: 0 });
  });

  it("204 — undefined", async () => {
    mockFetch({ "POST /api/v1/auth/logout": () => new Response(null, { status: 204 }) });
    await expect(api("/auth/logout", { method: "POST", auth: false })).resolves.toBeUndefined();
  });
});
