// @ts-check
// The site's only script, and nothing depends on it: pages read fine without it.
// It does two small things: the offline notice's date, and registering the service worker that
// keeps pages readable offline.
(() => {
  const root = document.documentElement;

  document.addEventListener("DOMContentLoaded", () => {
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
