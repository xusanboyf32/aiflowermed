import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { App } from "@/App";
import { clearSession, getAccessToken } from "@/lib/api";
import { USER, json, mockFetch, renderApp, token } from "@/test/utils";

afterEach(() => {
  vi.unstubAllGlobals();
  clearSession();
});

const BASE = {
  "POST /api/v1/auth/refresh": () => json(200, token()),
  "GET /api/v1/conversations/usage": () => json(200, { limit: 30, used: 0, remaining: 30, resets_at: "2026-12-07T19:00:00Z" }),
  "GET /api/v1/notifications/unread-count": () => json(200, { count: 0 }),
};

async function personal() {
  const heading = await screen.findByRole("heading", { name: "Shaxsiy ma'lumotlar" });   // sessiya tiklanishini kutadi
  return within(heading.closest("section")!);
}

describe("profil", () => {
  it("menyudan profilga o'tiladi", async () => {
    mockFetch(BASE);
    renderApp(<App />, "/");
    await userEvent.click(await screen.findByRole("button", { expanded: false, name: /ali/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: /Profil/ }));
    expect(await screen.findByRole("heading", { name: "Profil" })).toBeInTheDocument();
  });

  it("ma'lumotlar saqlanadi va sarlavhadagi ism yangilanadi", async () => {
    const f = mockFetch({
      ...BASE,
      "PATCH /api/v1/auth/me": () => json(200, { ...USER, first_name: "Rustam", phone: "+998901234567" }),
    });
    renderApp(<App />, "/profil");
    const form = await personal();
    await userEvent.type(form.getByLabelText("Ism"), "Rustam");
    await userEvent.type(form.getByLabelText("Telefon"), "90 123 45 67");
    await userEvent.click(form.getByRole("button", { name: "Saqlash" }));

    expect(await screen.findByText("Ma'lumotlar saqlandi.")).toBeInTheDocument();
    expect(form.getByLabelText("Telefon")).toHaveValue("+998901234567");     // backend formatlagani ko'rinadi
    expect(screen.getAllByText("Rustam").length).toBeGreaterThan(0);               // sarlavhada ham
    const body = JSON.parse(String(f.calls.find((c) => c.key === "PATCH /api/v1/auth/me")!.init!.body));
    expect(body).toEqual({ first_name: "Rustam", last_name: "", phone: "90 123 45 67" });
  });

  it("server xatosi ko'rsatiladi (masalan, noto'g'ri telefon)", async () => {
    mockFetch({
      ...BASE,
      "PATCH /api/v1/auth/me": () => json(422, { code: "invalid_profile", message: "O'zbekiston telefon raqamini kiriting." }),
    });
    renderApp(<App />, "/profil");
    const form = await personal();
    await userEvent.type(form.getByLabelText("Telefon"), "12345");
    await userEvent.click(form.getByRole("button", { name: "Saqlash" }));
    expect(await screen.findByText("O'zbekiston telefon raqamini kiriting.")).toBeInTheDocument();
  });
});

describe("parolni o'zgartirish", () => {
  it("parollar mos kelmasa — serverga bormaydi", async () => {
    const f = mockFetch(BASE);
    renderApp(<App />, "/profil");
    await userEvent.type(await screen.findByLabelText("Joriy parol"), "eski-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parol"), "yangi-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parolni takrorlang"), "yangi-parol-2");
    await userEvent.click(screen.getByRole("button", { name: "Parolni o'zgartirish" }));
    expect(screen.getByText("Parollar bir xil emas.")).toBeInTheDocument();
    expect(f.count("POST /api/v1/auth/change-password")).toBe(0);
  });

  it("yangi parol eskisi bilan bir xil bo'lmasin", async () => {
    mockFetch(BASE);
    renderApp(<App />, "/profil");
    await userEvent.type(await screen.findByLabelText("Joriy parol"), "bir-xil-parol");
    await userEvent.type(screen.getByLabelText("Yangi parol"), "bir-xil-parol");
    await userEvent.type(screen.getByLabelText("Yangi parolni takrorlang"), "bir-xil-parol");
    await userEvent.click(screen.getByRole("button", { name: "Parolni o'zgartirish" }));
    expect(screen.getByText("Yangi parol eskisidan farq qilsin.")).toBeInTheDocument();
  });

  it("muvaffaqiyat: yangi token olinadi, maydonlar tozalanadi", async () => {
    mockFetch({ ...BASE, "POST /api/v1/auth/change-password": () => json(200, token("parol-keyin")) });
    renderApp(<App />, "/profil");
    await userEvent.type(await screen.findByLabelText("Joriy parol"), "eski-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parol"), "yangi-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parolni takrorlang"), "yangi-parol-1");
    await userEvent.click(screen.getByRole("button", { name: "Parolni o'zgartirish" }));

    expect(await screen.findByText(/Parol o'zgartirildi/)).toBeInTheDocument();
    expect(getAccessToken()).toBe("parol-keyin");
    expect(screen.getByLabelText("Joriy parol")).toHaveValue("");
    expect(screen.getByLabelText("Yangi parol")).toHaveValue("");
  });

  it("joriy parol noto'g'ri — server xabari, maydonlar baribir tozalanadi", async () => {
    mockFetch({
      ...BASE,
      "POST /api/v1/auth/change-password": () => json(400, { code: "wrong_password", message: "Joriy parol noto'g'ri." }),
    });
    renderApp(<App />, "/profil");
    await userEvent.type(await screen.findByLabelText("Joriy parol"), "xato-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parol"), "yangi-parol-1");
    await userEvent.type(screen.getByLabelText("Yangi parolni takrorlang"), "yangi-parol-1");
    await userEvent.click(screen.getByRole("button", { name: "Parolni o'zgartirish" }));
    expect(await screen.findByText("Joriy parol noto'g'ri.")).toBeInTheDocument();
    expect(screen.getByLabelText("Joriy parol")).toHaveValue("");
  });
});
