import type { ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

import { Spinner } from "./Spinner";

type Variant = "primary" | "secondary" | "ghost";

const VARIANTS: Record<Variant, string> = {
  // Asosiy amal: yashil → moviy gradient (dizayn namunasidagi "Davom etish")
  primary:
    "bg-gradient-to-r from-brand-500 to-sky-brand text-white shadow-lg shadow-brand-500/20 " +
    "hover:brightness-110 active:brightness-95",
  secondary: "border border-line bg-surface-2 text-ink hover:bg-surface",
  ghost: "text-muted hover:bg-surface-2 hover:text-ink",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  loading?: boolean;
}

export function Button({ variant = "primary", loading = false, disabled, className, children, ...rest }: Props) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        "inline-flex h-11 items-center justify-center gap-2 rounded-xl px-5 text-sm font-semibold",
        "transition disabled:cursor-not-allowed disabled:opacity-60",
        VARIANTS[variant],
        className,
      )}
    >
      {loading && <Spinner className="size-4" />}
      {children}
    </button>
  );
}

export function IconButton({ className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { "aria-label": string }) {
  return (
    <button
      {...rest}
      className={cn(
        "relative grid size-11 place-items-center rounded-xl border border-line bg-surface-2 text-muted",
        "transition hover:text-ink",
        className,
      )}
    />
  );
}
