import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router";

import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { chatApi } from "@/lib/chat";
import { cn } from "@/lib/cn";
import { relativeTime } from "@/lib/time";

export function ConversationList({ onNavigate }: { onNavigate?: () => void }) {
  const { id: activeId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const { data, isPending, isError } = useQuery({
    queryKey: ["conversations"],
    queryFn: ({ signal }) => chatApi.list(signal),
  });

  const remove = useMutation({
    mutationFn: chatApi.remove,
    onSuccess: (_, id) => {
      setConfirmId(null);
      queryClient.removeQueries({ queryKey: ["conversation", id] });
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (id === activeId) navigate("/chat", { replace: true });
    },
  });

  return (
    <nav aria-label="Suhbatlar" className="flex h-full flex-col gap-3">
      <Button onClick={() => { navigate("/chat"); onNavigate?.(); }} className="w-full">
        <Plus aria-hidden className="size-4" /> Yangi suhbat
      </Button>
      <div className="-mx-1 flex-1 overflow-y-auto px-1">
        {isPending && <div className="grid place-items-center py-8"><Spinner className="text-muted" /></div>}
        {isError && <p className="px-2 py-4 text-sm text-red-500">Ro'yxatni yuklab bo'lmadi.</p>}
        {data?.items.length === 0 && <p className="px-2 py-4 text-sm text-faint">Hali suhbat yo'q.</p>}
        <ul className="space-y-1">
          {data?.items.map((c) => (
            <li key={c.id} className="group relative">
              {confirmId === c.id ? (
                <div className="flex items-center gap-2 rounded-xl border border-red-400/30 bg-red-500/10 px-3 py-2 text-sm">
                  <span className="flex-1 text-red-700 dark:text-red-300">O'chirilsinmi?</span>
                  <button onClick={() => remove.mutate(c.id)} disabled={remove.isPending}
                    className="font-semibold text-red-600 hover:underline dark:text-red-400">Ha</button>
                  <button onClick={() => setConfirmId(null)} className="text-muted hover:underline">Yo'q</button>
                </div>
              ) : (
                <>
                  <NavLink
                    to={`/chat/${c.id}`}
                    onClick={onNavigate}
                    className={({ isActive }) => cn(
                      "flex items-start gap-2.5 rounded-xl px-3 py-2.5 pr-10 transition",
                      isActive ? "bg-surface-2 text-ink" : "text-muted hover:bg-surface-2/60 hover:text-ink",
                    )}
                  >
                    <MessageSquare aria-hidden className="mt-0.5 size-4 shrink-0 text-brand-400" />
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{c.title}</span>
                      <span className="block text-xs text-faint">{relativeTime(c.updated_at)}</span>
                    </span>
                  </NavLink>
                  <button
                    onClick={() => setConfirmId(c.id)}
                    aria-label={`"${c.title}" suhbatini o'chirish`}
                    className="absolute right-2 top-2.5 rounded-lg p-1 text-faint opacity-100 transition hover:bg-red-500/10 hover:text-red-500 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      </div>
    </nav>
  );
}
