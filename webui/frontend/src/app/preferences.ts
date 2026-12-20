import { useEffect, useState } from "react";
import type { Theme } from "./constants";

export function useThemePreference() {
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem("cf-theme");
    return saved === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("cf-theme", theme);
  }, [theme]);

  return [theme, setTheme] as const;
}

export function useSidebarPinned() {
  const [pinned, setPinned] = useState(() => {
    const saved = localStorage.getItem("cf-sidebar-pinned");
    return saved !== "0";
  });

  useEffect(() => {
    localStorage.setItem("cf-sidebar-pinned", pinned ? "1" : "0");
  }, [pinned]);

  return [pinned, setPinned] as const;
}
