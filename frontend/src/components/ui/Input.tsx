import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from "react";

import { cn } from "@/lib/cn";

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  icon?: ReactNode;
  error?: string | null;
  trailing?: ReactNode;
}

/** Yorliq (label) bilan bog'langan input: ekran o'quvchi xatoni ham o'qiydi (aria-describedby). */
export const Input = forwardRef<HTMLInputElement, Props>(function Input(
  { label, icon, error, trailing, className, id, ...rest }, ref,
) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const errorId = `${inputId}-error`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={inputId} className="text-sm font-medium text-muted">{label}</label>
      <div
        className={cn(
          "flex h-12 items-center gap-3 rounded-xl border bg-surface-2 px-3 transition",
          "focus-within:border-brand-400/70 focus-within:ring-2 focus-within:ring-brand-400/20",
          error ? "border-red-400/60" : "border-line",
        )}
      >
        {icon && <span aria-hidden className="grid size-7 place-items-center rounded-lg bg-brand-500/10 text-brand-400">{icon}</span>}
        <input
          ref={ref}
          id={inputId}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          className={cn("h-full min-w-0 flex-1 bg-transparent text-ink outline-none placeholder:text-faint", className)}
          {...rest}
        />
        {trailing}
      </div>
      {error && <p id={errorId} role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
    </div>
  );
});
