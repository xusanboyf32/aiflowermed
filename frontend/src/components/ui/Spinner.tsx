import { LoaderCircle } from "lucide-react";

import { cn } from "@/lib/cn";

export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle aria-hidden className={cn("size-5 animate-spin", className)} />;
}

export function FullScreenSpinner() {
  return (
    <div className="app-backdrop grid min-h-full place-items-center" role="status" aria-label="Yuklanmoqda">
      <Spinner className="size-8 text-brand-400" />
    </div>
  );
}
