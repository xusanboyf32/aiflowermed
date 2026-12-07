import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";

import { AuthProvider } from "@/auth/AuthProvider";
import type { TokenResponse, User } from "@/lib/types";
import { createQueryClient } from "@/lib/queryClient";

/** Soxta backend: [metod yo'l] → javob. Har chaqiruv yoziladi (calls). */
export type Handler = (init: RequestInit | undefined) => Response | Promise<Response>;

export function json(status: number, body?: unknown, headers: Record<string, string> = {}): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json", ...headers },
  });
}

export function mockFetch(routes: Record<string, Handler | Handler[]>) {
  const calls: { key: string; init: RequestInit | undefined }[] = [];
  const queues = Object.fromEntries(Object.entries(routes).map(([k, v]) => [k, Array.isArray(v) ? [...v] : v]));
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${String(input)}`;
    calls.push({ key, init });
    const route = queues[key];
    const handler = Array.isArray(route) ? (route.length > 1 ? route.shift() : route[0]) : route;
    if (!handler) return json(404, { code: "not_found", message: `test: ${key} yo'q` });
    return handler(init);
  });
  vi.stubGlobal("fetch", fn);
  return { fn, calls, count: (key: string) => calls.filter((c) => c.key === key).length };
}

export const USER: User = {
  id: "u1", username: "ali", first_name: null, last_name: null, phone: null, created_at: "2026-12-07T00:00:00Z",
};

export function token(t = "tok-1"): TokenResponse {
  return { access_token: t, token_type: "bearer", expires_in: 900, user: USER };
}

export function renderApp(ui: ReactElement, path = "/") {
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>{ui}</AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** SSE javob: hodisalar ixtiyoriy bo'laklarga bo'linib keladi (tarmoqdagidek) */
export function sse(events: [string, unknown][], chunkSize = 7): Response {
  const text = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
  const bytes = new TextEncoder().encode(text);
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize));
      controller.close();
    },
  });
  return new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
