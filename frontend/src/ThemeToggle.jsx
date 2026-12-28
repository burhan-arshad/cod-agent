import { useEffect, useState } from "react";

export default function ThemeToggle() {
  const [theme, setTheme] = useState(document.documentElement.dataset.bsTheme);

  useEffect(() => {
    document.documentElement.dataset.bsTheme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);

  return (
    <button type="button" className="btn btn-sm btn-line" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
      {theme === "dark" ? "☀ Light" : "☾ Dark"}
    </button>
  );
}