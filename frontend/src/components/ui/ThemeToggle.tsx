import { Moon, Sun } from "lucide-react";

import { useTheme } from "@/lib/theme";

import { IconButton } from "./Button";

export function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const label = theme === "dark" ? "Yorug' rejimga o'tish" : "Qorong'i rejimga o'tish";
  return (
    <IconButton aria-label={label} title={label} onClick={toggle} className="text-amber-400 hover:text-amber-300">
      {theme === "dark" ? <Sun className="size-5" /> : <Moon className="size-5" />}
    </IconButton>
  );
}
