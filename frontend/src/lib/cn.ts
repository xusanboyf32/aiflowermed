import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// O'zimizning rang nomlarimiz (text-muted, bg-surface-2 ...) ham "rang" deb tanilsin —
// aks holda <IconButton className="text-amber-400"> dagi rang text-muted bilan to'qnashardi.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      color: ["canvas", "surface", "surface-2", "line", "ink", "muted", "faint", "sky-brand"],
    },
  },
});

/** Klasslarni birlashtiradi; zid klasslarda (ikki xil rang) — oxirgisi g'olib. */
export function cn(...values: ClassValue[]): string {
  return twMerge(clsx(values));
}
