// Applies the stored colour theme before first paint (loaded blocking in <head>).
// localStorage "beacon-theme": "light" | "dark" | absent (follow the system preference).
(() => {
  let stored = null;
  try {
    stored = window.localStorage.getItem("beacon-theme");
  } catch {
    // Storage may be unavailable (privacy mode): fall back to the system preference.
  }
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const dark = stored === "dark" || (stored === null && prefersDark);
  document.documentElement.classList.toggle("dark", dark);
})();
