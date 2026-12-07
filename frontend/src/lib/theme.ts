import { useCallback, useEffect, useState } from "react";

// Mavzu — maxfiy ma'lumot emas, localStorage'da saqlash xavfsiz (token esa hech qachon u yerda emas).
const KEY = "aifm-theme";
export type Theme = "dark" | "light";

function readTheme(): Theme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark"; // ba'zi brauzerlarda (maxfiy rejim) localStorage ishlamaydi
  }
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      /* saqlanmasa ham mavzu shu sessiyada ishlaydi */
    }
  }, [theme]);
  const toggle = useCallback(() => setTheme((t) => (t === "dark" ? "light" : "dark")), []);
  return { theme, toggle };
}
