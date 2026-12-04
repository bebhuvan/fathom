// @ts-check
// The site's only script, and nothing depends on it: pages read fine without it.
// It does three small things: the theme switch, the offline notice's date, and registering the
// service worker that keeps pages readable offline.
(() => {
  const root = document.documentElement;
  const KEY = "fathom-theme";
  const order = ["system", "light", "dark"];

  /** @returns {string} */
  const stored = () => {
    try {
      return localStorage.getItem(KEY) ?? "system";
    } catch {
      return "system";
    }
  };
  /** @param {string} theme */
  const apply = (theme) => {
    if (theme === "light" || theme === "dark") root.dataset["theme"] = theme;
    else delete root.dataset["theme"];
  };
  apply(stored());

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector("[data-theme-toggle]");
    if (button instanceof HTMLButtonElement) {
      button.hidden = false;
      const label = () => (button.textContent = `Theme: ${stored()}`);
      label();
      button.addEventListener("click", () => {
        const next = order[(order.indexOf(stored()) + 1) % order.length] ?? "system";
        try {
          localStorage.setItem(KEY, next);
        } catch {
          // Private browsing can refuse storage; the switch still works for this page.
        }
        apply(next);
        button.textContent = `Theme: ${next}`;
      });
    }

    const saved = root.dataset["offlineSaved"];
    const slot = document.querySelector("[data-saved-at]");
    if (saved && slot) {
      slot.textContent = new Date(saved).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Kolkata",
      });
    }
  });

  if ("serviceWorker" in navigator) {
    let refreshing = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (refreshing) return;
      const brokenCss = Array.from(document.querySelectorAll('link[rel="stylesheet"]')).some(
        (el) => el instanceof HTMLLinkElement && el.sheet === null,
      );
      if (brokenCss) {
        refreshing = true;
        window.location.reload();
      }
    });
    window.addEventListener("load", () => {
      navigator.serviceWorker
        .register("/sw.js")
        .then((reg) => reg.update())
        .catch((error) => {
          console.warn("Offline reading is unavailable:", error);
        });
    });
  }
})();
