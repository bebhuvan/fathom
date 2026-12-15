// @ts-check
// Runs synchronously in <head> before paint so a saved dark/light preference never flashes.
(() => {
  try {
    const saved = localStorage.getItem("pry-theme");
    if (saved === "light" || saved === "dark") {
      document.documentElement.dataset["theme"] = saved;
    }
  } catch {
    // Private browsing or blocked storage: fall back to system prefers-color-scheme.
  }
})();
