import { BadgeCheck, Eye, EyeOff, Leaf, Lock, MessageCircle, ShieldCheck, Sparkles, User, UserCog } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { safeRedirect, type FromState } from "@/auth/guards";
import { useAuth } from "@/auth/useAuth";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { PASSWORD_MAX, USERNAME_MAX, passwordProblem, usernameProblem } from "@/lib/validation";

type Mode = "login" | "register";

const FEATURES = [
  { icon: Leaf, title: "Rasm orqali tashxis", text: "Barg rasmini yuboring — kasallik bir necha soniyada aniqlanadi" },
  { icon: UserCog, title: "Haqiqiy agronom", text: "Model ishonmasa, rasmni mutaxassis ko'rib chiqadi" },
  { icon: BadgeCheck, title: "Rasmiy dozalar", text: "Preparat me'yorlari davlat ro'yxatidagi yorliqlardan" },
  { icon: MessageCircle, title: "AI agronom", text: "Ekin, sug'orish, o'g'it bo'yicha savollarga javob" },
];

export function AuthPage({ mode }: { mode: Mode }) {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<{ username?: string | null; password?: string | null; form?: string }>({});
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    // Kirishda parol qoidasini tekshirmaymiz: eski parol qoidaga mos kelmasligi mumkin — server hal qiladi
    const next = {
      username: usernameProblem(username),
      password: isLogin ? (password ? null : "Parolni kiriting.") : passwordProblem(password),
    };
    setErrors(next);
    if (next.username || next.password) return;

    setBusy(true);
    try {
      await (isLogin ? login(username, password) : register(username, password));
      navigate(safeRedirect((location.state as FromState | null)?.from), { replace: true });
    } catch (err) {
      setErrors({ form: err instanceof ApiError ? err.message : "Kutilmagan xatolik. Qayta urinib ko'ring." });
      setPassword(""); // xato bo'lsa parol maydonda qolib ketmasin
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-backdrop min-h-full">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <ThemeToggle />
      </header>

      <main className="mx-auto grid max-w-6xl gap-10 px-4 pb-16 pt-4 sm:px-6 lg:grid-cols-2 lg:items-start lg:pt-10">
        <section className="space-y-6">
          <span className="inline-flex items-center gap-2 rounded-full border border-brand-400/30 bg-brand-500/10 px-3 py-1 text-sm font-medium text-brand-400">
            <Sparkles aria-hidden className="size-4" /> O'zbekiston dehqonlari uchun
          </span>
          <h1 className="text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
            Ekiningizni <span className="text-gradient">AI agronom</span> bilan asrang
          </h1>
          <p className="max-w-lg text-lg text-muted">
            Kasal barg rasmini yuboring — kasallik, nima qilish kerakligi va rasmiy dozalar o'zbek tilida.
          </p>
          <ul className="grid gap-3 sm:grid-cols-2">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="card flex gap-3 p-4">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-500/10 text-brand-400">
                  <Icon aria-hidden className="size-5" />
                </span>
                <span>
                  <span className="block font-semibold">{title}</span>
                  <span className="block text-sm text-muted">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="card p-6 sm:p-8" aria-labelledby="auth-title">
          <div role="tablist" className="mb-6 grid grid-cols-2 rounded-xl bg-surface-2 p-1">
            {(["login", "register"] as const).map((m) => (
              <Link
                key={m}
                to={m === "login" ? "/kirish" : "/royxat"}
                state={location.state}
                role="tab"
                aria-selected={mode === m}
                className={cn(
                  "rounded-lg py-2 text-center text-sm font-semibold transition",
                  mode === m ? "bg-surface text-ink shadow" : "text-muted hover:text-ink",
                )}
              >
                {m === "login" ? "Kirish" : "Ro'yxatdan o'tish"}
              </Link>
            ))}
          </div>

          <h2 id="auth-title" className="text-2xl font-bold">{isLogin ? "Xush kelibsiz" : "Hisob yaratish"}</h2>
          <p className="mb-6 mt-1 text-sm text-muted">
            {isLogin ? "Login va parolingizni kiriting" : "Bir daqiqa — va AI agronom sizning xizmatingizda"}
          </p>

          <form onSubmit={onSubmit} noValidate className="space-y-4">
            <Input
              label="Login"
              icon={<User className="size-4" />}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              error={errors.username}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={USERNAME_MAX}
              placeholder="masalan: ali_dehqon"
              required
            />
            <Input
              label="Parol"
              icon={<Lock className="size-4" />}
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={errors.password}
              autoComplete={isLogin ? "current-password" : "new-password"}
              maxLength={PASSWORD_MAX}
              placeholder={isLogin ? "••••••••" : "kamida 8 belgi"}
              required
              trailing={
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Parolni yashirish" : "Parolni ko'rsatish"}
                  className="text-faint hover:text-ink"
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              }
            />

            {errors.form && (
              <p role="alert" className="rounded-xl border border-red-400/30 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">
                {errors.form}
              </p>
            )}

            <Button type="submit" loading={busy} className="w-full">
              {isLogin ? "Kirish" : "Ro'yxatdan o'tish"}
            </Button>
          </form>

          <p className="mt-6 flex items-center justify-center gap-2 text-xs text-faint">
            <ShieldCheck aria-hidden className="size-4 text-brand-400" />
            Parolingiz shifrlangan holda saqlanadi
          </p>
        </section>
      </main>
    </div>
  );
}
