// @ts-check
// The site's only script, and nothing depends on it: pages read fine without it.
// It does five small things: the offline notice's date; registering the service worker that keeps
// pages readable offline; the phone's slim bar (shown once the masthead has scrolled away, marking
// the home section you are in); the "Share" link under long reads (only where the browser has a
// share menu); and the feed address's "Copy" link (only where the browser can copy).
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

  document.addEventListener("DOMContentLoaded", () => {
    const bar = document.querySelector(".speedbar");
    const mast = document.querySelector(".mast");
    if (bar && mast && "IntersectionObserver" in window) {
      new IntersectionObserver(([e]) => bar.classList.toggle("is-on", !e?.isIntersecting), {
        rootMargin: "-40px 0px 0px 0px",
      }).observe(mast);
      const links = /** @type {HTMLAnchorElement[]} */ ([...bar.querySelectorAll("a[data-sec]")]);
      const seen = new Map();
      const io = new IntersectionObserver(
        (entries) => {
          for (const e of entries) seen.set(e.target.id, e.isIntersecting);
          let current = "";
          for (const [id, visible] of seen) if (visible) current = id;
          for (const a of links) {
            if (a.dataset["sec"] === current) a.setAttribute("aria-current", "location");
            else a.removeAttribute("aria-current");
          }
        },
        { rootMargin: "-45% 0px -54% 0px" },
      );
      for (const a of links) {
        const sec = document.getElementById(a.dataset["sec"] ?? "");
        if (sec) {
          seen.set(sec.id, false);
          io.observe(sec);
        }
      }
    }

    if ("share" in navigator) {
      for (const b of /** @type {NodeListOf<HTMLButtonElement>} */ (
        document.querySelectorAll(".later-share")
      )) {
        b.hidden = false;
        b.addEventListener("click", () => {
          navigator.share({ url: b.dataset["url"] ?? "", title: b.dataset["title"] ?? "" }).catch((error) => {
            // Closing the share menu is not a failure; anything else is worth a note.
            if (!(error instanceof DOMException && error.name === "AbortError")) {
              console.warn("Sharing failed:", error);
            }
          });
        });
      }
    }

    if (navigator.clipboard) {
      for (const b of /** @type {NodeListOf<HTMLButtonElement>} */ (
        document.querySelectorAll(".copy-feed")
      )) {
        b.hidden = false;
        b.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(b.dataset["copy"] ?? "");
            b.textContent = "Copied";
          } catch {
            // Copying can be refused; select the address so the reader can copy it themselves.
            const code = b.parentElement?.querySelector("code");
            if (code) getSelection()?.selectAllChildren(code);
            b.textContent = "Selected";
          }
          setTimeout(() => (b.textContent = "Copy"), 2000);
        });
      }
    }
  });
})();
