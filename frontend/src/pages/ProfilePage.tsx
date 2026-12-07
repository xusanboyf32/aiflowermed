import { CheckCircle2, KeyRound, Lock, Phone, UserRound } from "lucide-react";
import { useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";

import { useAuth } from "@/auth/useAuth";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ApiError, api } from "@/lib/api";
import type { TokenResponse, User } from "@/lib/types";
import { PASSWORD_MAX, passwordProblem } from "@/lib/validation";

const NAME_MAX = 100;

function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Kutilmagan xatolik. Qayta urinib ko'ring.";
}

function Section({ icon, title, hint, children }: { icon: ReactNode; title: string; hint: string; children: ReactNode }) {
  return (
    <section className="card p-6 sm:p-8">
      <div className="mb-6 flex items-start gap-3">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-400">{icon}</span>
        <div>
          <h2 className="text-xl font-bold">{title}</h2>
          <p className="text-sm text-muted">{hint}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

function Notice({ kind, children }: { kind: "ok" | "error"; children: ReactNode }) {
  return kind === "ok" ? (
    <p role="status" className="flex items-center gap-2 rounded-xl border border-brand-400/30 bg-brand-500/10 px-3 py-2 text-sm text-brand-600 dark:text-brand-300">
      <CheckCircle2 aria-hidden className="size-4 shrink-0" /> {children}
    </p>
  ) : (
    <p role="alert" className="rounded-xl border border-red-400/30 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">
      {children}
    </p>
  );
}

function PersonalForm({ user }: { user: User }) {
  const { updateUser } = useAuth();
  const [form, setForm] = useState({
    first_name: user.first_name ?? "", last_name: user.last_name ?? "", phone: user.phone ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => {
    setForm((f) => ({ ...f, [key]: e.target.value }));
    setNotice(null);
  };

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      // Bo'sh maydon → backend uni tozalaydi; telefon formatini backend tekshiradi va +998XXXXXXXXX ga keltiradi
      const updated = await api<User>("/auth/me", { method: "PATCH", json: form });
      updateUser(updated);
      setForm({ first_name: updated.first_name ?? "", last_name: updated.last_name ?? "", phone: updated.phone ?? "" });
      setNotice({ kind: "ok", text: "Ma'lumotlar saqlandi." });
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Ism" value={form.first_name} onChange={set("first_name")} autoComplete="given-name" maxLength={NAME_MAX} placeholder="Ismingiz" />
        <Input label="Familiya" value={form.last_name} onChange={set("last_name")} autoComplete="family-name" maxLength={NAME_MAX} placeholder="Familiyangiz" />
      </div>
      <Input
        label="Telefon"
        icon={<Phone className="size-4" />}
        type="tel"
        inputMode="tel"
        value={form.phone}
        onChange={set("phone")}
        autoComplete="tel"
        maxLength={40}
        placeholder="+998 90 123 45 67"
      />
      {notice && <Notice kind={notice.kind}>{notice.text}</Notice>}
      <Button type="submit" loading={busy}>Saqlash</Button>
    </form>
  );
}

function PasswordForm() {
  const { user, applyToken } = useAuth();
  const [form, setForm] = useState({ old: "", next: "", repeat: "" });
  const [errors, setErrors] = useState<{ old?: string | null; next?: string | null; repeat?: string | null }>({});
  const [notice, setNotice] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => {
    setForm((f) => ({ ...f, [key]: e.target.value }));
    setNotice(null);
  };

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const next = {
      old: form.old ? null : "Joriy parolni kiriting.",
      next: passwordProblem(form.next) ?? (form.next && form.next === form.old ? "Yangi parol eskisidan farq qilsin." : null),
      repeat: form.repeat === form.next ? null : "Parollar bir xil emas.",
    };
    setErrors(next);
    if (next.old || next.next || next.repeat) return;

    setBusy(true);
    try {
      const data = await api<TokenResponse>("/auth/change-password", {
        method: "POST", json: { old_password: form.old, new_password: form.next },
      });
      applyToken(data); // eski access tokenlar endi yaroqsiz — yangisi bilan davom etamiz
      setNotice({ kind: "ok", text: "Parol o'zgartirildi. Boshqa qurilmalardagi sessiyalar yopildi." });
    } catch (err) {
      setNotice({ kind: "error", text: errorText(err) });
    } finally {
      setForm({ old: "", next: "", repeat: "" }); // parollar ekranda qolib ketmasin
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      {/* Parol menejerlari qaysi akkaunt ekanini bilishi uchun (yashirin, faqat o'qish uchun) */}
      <input type="text" name="username" autoComplete="username" value={user?.username ?? ""} readOnly hidden />
      <Input label="Joriy parol" icon={<Lock className="size-4" />} type="password" value={form.old} onChange={set("old")}
        error={errors.old} autoComplete="current-password" maxLength={PASSWORD_MAX} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Yangi parol" type="password" value={form.next} onChange={set("next")} error={errors.next}
          autoComplete="new-password" maxLength={PASSWORD_MAX} placeholder="kamida 8 belgi" />
        <Input label="Yangi parolni takrorlang" type="password" value={form.repeat} onChange={set("repeat")}
          error={errors.repeat} autoComplete="new-password" maxLength={PASSWORD_MAX} />
      </div>
      {notice && <Notice kind={notice.kind}>{notice.text}</Notice>}
      <Button type="submit" variant="secondary" loading={busy}>Parolni o'zgartirish</Button>
    </form>
  );
}

export function ProfilePage() {
  const { user } = useAuth();
  if (!user) return null;
  const since = new Date(user.created_at).toLocaleDateString("uz-UZ", { year: "numeric", month: "long", day: "numeric" });
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Profil</h1>
        <p className="mt-1 text-muted">
          Login: <span className="font-semibold text-ink">{user.username}</span> · A'zo bo'lgan sana: {since}
        </p>
      </div>
      <Section icon={<UserRound className="size-5" />} title="Shaxsiy ma'lumotlar" hint="Agronom siz bilan bog'lanishi uchun foydali">
        <PersonalForm user={user} />
      </Section>
      <Section icon={<KeyRound className="size-5" />} title="Parolni o'zgartirish" hint="O'zgartirilgach, boshqa qurilmalardan chiqib ketiladi">
        <PasswordForm />
      </Section>
    </div>
  );
}
