import { AlertTriangle, ExternalLink, Pill } from "lucide-react";

import type { Dose } from "@/lib/chat";

const NOTE =
  "Me'yorlar Rossiya va Polsha davlat ro'yxatidagi rasmiy yorliqlardan. Qadog'ingiz yorlig'idagi raqam boshqacha " +
  "bo'lsa — o'sha yorliqqa amal qiling. Qo'lqop va niqob taqing, shamolsiz paytda seping.";

/** Faqat https havola — boshqa sxema (javascript: va h.k.) bo'lsa havola chizilmaydi */
function safeUrl(url: string): string | null {
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

/** Ko'rsatiladigan qatorlar: [nomi, qiymati]. Bo'sh maydon — qator yo'q */
export function doseRows(d: Dose): [string, string][] {
  const rows: [string, string | null | undefined][] = [
    ["10 litr suvga", d.per_10l],
    ["1 sotixga (100 m²)", d.per_sotix],
    ["Eritma (1 sotixga)", d.water],
    ["Gektariga", d.per_ha],
    ["Takrorlash", d.interval],
    ["Mavsumda", d.max_treatments ? `ko'pi bilan ${d.max_treatments} marta` : null],
    ["Hosil yig'ish", d.waiting_days != null
      ? `oxirgi ishlovdan ${d.waiting_days} kun o'tib`
      : d.per_10l || d.per_sotix ? "kutish muddatini yorliqdan o'qing" : null],
  ];
  return rows.filter((r): r is [string, string] => Boolean(r[1]));
}

function DoseItem({ dose }: { dose: Dose }) {
  const url = safeUrl(dose.source);
  return (
    <article aria-label={dose.product} className="rounded-xl border border-line bg-surface p-3">
      <h4 className="font-sans font-semibold text-ink">{dose.product}</h4>
      <p className="text-xs text-faint">{dose.active}</p>
      <p className="mt-2 flex flex-wrap gap-1.5 text-xs">
        <span className="rounded-md bg-brand-500/10 px-1.5 py-0.5 text-brand-600 dark:text-brand-300">{dose.where}</span>
        <span className="rounded-md bg-surface-2 px-1.5 py-0.5 text-muted">{dose.target}</span>
      </p>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        {doseRows(dose).map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted">{label}</dt>
            <dd className="font-medium text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      {dose.warning && (
        <p className="mt-2 flex gap-1.5 rounded-lg bg-amber-500/10 p-2 text-xs text-amber-700 dark:text-amber-300">
          <AlertTriangle aria-hidden className="mt-0.5 size-3.5 shrink-0" /> {dose.warning}
        </p>
      )}
      {url && (
        <a href={url} target="_blank" rel="noopener noreferrer"
          className="mt-2 inline-flex items-center gap-1 text-xs text-faint underline-offset-2 hover:text-brand-500 hover:underline">
          Rasmiy yorliq <ExternalLink aria-hidden className="size-3" />
        </a>
      )}
    </article>
  );
}

/** Javob ostidagi dozalar kartochkasi: har preparat — alohida, raqamlar nomlangan qatorlarda */
export function DosesCard({ doses }: { doses: Dose[] }) {
  return (
    <section aria-label="Dozalar" className="mt-3 rounded-2xl border border-brand-400/25 bg-brand-500/5 p-3">
      <h3 className="mb-2 flex items-center gap-2 font-sans text-sm font-semibold text-brand-600 dark:text-brand-300">
        <Pill aria-hidden className="size-4" /> Dozalar — rasmiy yorliq bo'yicha
      </h3>
      <div className={doses.length > 1 ? "grid gap-2 sm:grid-cols-2" : "grid"}>
        {doses.map((d) => <DoseItem key={d.product} dose={d} />)}
      </div>
      <p className="mt-2 text-xs text-faint">{NOTE}</p>
    </section>
  );
}
