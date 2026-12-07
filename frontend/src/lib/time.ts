const MINUTE = 60_000;

// Brauzerlarning "uz-UZ" lokali oy nomini noto'g'ri beradi ("M12") — nomlar o'zimizda
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];

/** "3-dekabr", yil boshqa bo'lsa "3-dekabr, 2025" */
export function dayMonth(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const base = `${d.getDate()}-${MONTHS[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? base : `${base}, ${d.getFullYear()}`;
}

/** "hozir", "5 daqiqa oldin", "kecha", "3-dekabr" */
export function relativeTime(iso: string, now = Date.now()): string {
  const t = new Date(iso).getTime();
  const diff = now - t;
  if (diff < MINUTE) return "hozir";
  if (diff < 60 * MINUTE) return `${Math.floor(diff / MINUTE)} daqiqa oldin`;
  if (diff < 24 * 60 * MINUTE) return `${Math.floor(diff / (60 * MINUTE))} soat oldin`;
  if (diff < 48 * 60 * MINUTE) return "kecha";
  return dayMonth(iso, new Date(now));
}

/** "14:05" */
export function clockTime(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
