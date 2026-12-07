import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, UserCog } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { IconButton } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { relativeTime } from "@/lib/time";
import type { AppNotification, NotificationsPage, UnreadCount } from "@/lib/types";

export function NotificationsMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // Polling: har 30 soniyada faqat SON (arzon). Ro'yxat — menyu ochilganda.
  const count = useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: ({ signal }) => api<UnreadCount>("/notifications/unread-count", { signal }),
    refetchInterval: 30_000,
  });
  const list = useQuery({
    queryKey: ["notifications", "list"],
    queryFn: ({ signal }) => api<NotificationsPage>("/notifications?limit=15", { signal }),
    enabled: open,
  });

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const markRead = useMutation({ mutationFn: (id: string) => api<void>(`/notifications/${id}/read`, { method: "POST" }), onSettled: refresh });
  const readAll = useMutation({ mutationFn: () => api<void>("/notifications/read-all", { method: "POST" }), onSettled: refresh });

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  function openItem(n: AppNotification) {
    if (!n.read_at) markRead.mutate(n.id);
    setOpen(false);
    void queryClient.invalidateQueries({ queryKey: ["conversation", n.conversation_id] });
    navigate(`/chat/${n.conversation_id}#m-${n.message_id}`);
  }

  const unread = count.data?.count ?? 0;
  return (
    <div ref={ref} className="relative">
      <IconButton aria-label={unread ? `Bildirishnomalar: ${unread} ta yangi` : "Bildirishnomalar"}
        aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <Bell className="size-5" />
        {unread > 0 && (
          <span className="absolute -right-1 -top-1 grid min-w-5 place-items-center rounded-full bg-brand-500 px-1 text-xs font-bold text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </IconButton>
      {open && (
        <div role="menu" aria-label="Bildirishnomalar" className="card absolute bg-surface right-0 z-20 mt-2 w-80 max-w-[calc(100vw-2rem)] p-2 shadow-xl">
          <div className="flex items-center justify-between px-2 py-1">
            <p className="text-sm font-semibold">Bildirishnomalar</p>
            {unread > 0 && (
              <button onClick={() => readAll.mutate()} className="flex items-center gap-1 text-xs text-brand-400 hover:underline">
                <CheckCheck aria-hidden className="size-3.5" /> Hammasi o'qildi
              </button>
            )}
          </div>
          {list.isPending && <div className="grid place-items-center py-6"><Spinner className="text-muted" /></div>}
          {list.data?.items.length === 0 && <p className="px-2 py-6 text-center text-sm text-faint">Hozircha bildirishnoma yo'q.</p>}
          <ul className="max-h-96 overflow-y-auto">
            {list.data?.items.map((n) => (
              <li key={n.id}>
                <button role="menuitem" onClick={() => openItem(n)}
                  className={cn("flex w-full gap-3 rounded-lg px-2 py-2.5 text-left transition hover:bg-surface-2",
                    !n.read_at && "bg-brand-500/5")}>
                  <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-lg bg-amber-500/15 text-amber-500">
                    <UserCog className="size-4" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className={cn("block text-sm", n.read_at ? "text-muted" : "font-medium text-ink")}>{n.text}</span>
                    <span className="block text-xs text-faint">{relativeTime(n.created_at)}</span>
                  </span>
                  {!n.read_at && <span aria-label="o'qilmagan" className="mt-1.5 size-2 shrink-0 rounded-full bg-brand-500" />}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
