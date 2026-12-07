import { Sprout } from "lucide-react";

export function Logo({ subtitle = "Aqlli agronom" }: { subtitle?: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className="grid size-10 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-sky-brand text-white shadow-lg shadow-brand-500/25">
        <Sprout aria-hidden className="size-5" />
      </span>
      <span className="leading-tight">
        <span className="block font-display text-lg font-bold tracking-tight">aiflowermed</span>
        <span className="block text-xs font-medium text-brand-400">{subtitle}</span>
      </span>
    </div>
  );
}
