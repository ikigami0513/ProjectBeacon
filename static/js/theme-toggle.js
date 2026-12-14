// Light/dark toggle button: [data-theme-toggle] flips the theme and remembers the choice.
(() => {
  const root = document.documentElement;

  function sync(button) {
    const dark = root.classList.contains("dark");
    button.setAttribute("aria-pressed", String(dark));
    button.setAttribute(
      "aria-label",
      dark ? button.dataset.labelToLight : button.dataset.labelToDark,
    );
  }

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    sync(button);
    button.addEventListener("click", () => {
      const dark = root.classList.toggle("dark");
      try {
        window.localStorage.setItem("beacon-theme", dark ? "dark" : "light");
      } catch {
        // Not persisted when storage is unavailable; the toggle still works for this page.
      }
      sync(button);
    });
  });
})();
