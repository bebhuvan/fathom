// v24 mock-up: the slim bar appears once the masthead has scrolled away, and on the home page it
// shows which speed you are in. Without this script the bar simply never appears; nothing breaks.
(() => {
  // The typeface trial: Newsreader (the site's) or Piazzolla, remembered across pages;
  // ?face=piazzolla in the address overrides, for side-by-side pictures.
  const root = document.documentElement;
  const asked = new URLSearchParams(location.search).get("face");
  const setFace = (face) => {
    root.classList.toggle("face-piazzolla", face === "piazzolla");
    for (const b of document.querySelectorAll("[data-face]")) b.setAttribute("aria-pressed", String(b.dataset.face === face));
  };
  const face = asked || localStorage.getItem("v24-face") || "newsreader";
  setFace(face);
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-face]");
    if (!b) return;
    localStorage.setItem("v24-face", b.dataset.face);
    setFace(b.dataset.face);
  });
  if (location.search.includes("shot")) document.documentElement.classList.add("v24-shot");
  const bar = document.querySelector(".speedbar");
  const mast = document.querySelector(".mast");
  if (!bar || !mast || !("IntersectionObserver" in window)) return;

  new IntersectionObserver(([e]) => bar.classList.toggle("is-on", !e.isIntersecting), {
    rootMargin: "-40px 0px 0px 0px",
  }).observe(mast);

  const links = [...bar.querySelectorAll("a[data-sec]")];
  if (!links.length) return;
  const seen = new Map();
  const mark = () => {
    let current = null;
    for (const [id, visible] of seen) if (visible) current = id;
    for (const a of links) a.toggleAttribute("aria-current", a.dataset.sec === current);
  };
  const io = new IntersectionObserver(
    (entries) => {
      for (const e of entries) seen.set(e.target.id, e.isIntersecting);
      mark();
    },
    { rootMargin: "-45% 0px -54% 0px" },
  );
  for (const a of links) {
    const sec = document.getElementById(a.dataset.sec);
    if (sec) {
      seen.set(sec.id, false);
      io.observe(sec);
    }
  }
})();

// Read later and the feed address: plain links work without this; the script only adds the
// phone's share menu (where the browser has one) and a copy button (where it can copy).
(() => {
  if (navigator.share) {
    for (const b of document.querySelectorAll(".later-share")) {
      b.hidden = false;
      b.addEventListener("click", () => navigator.share({ url: b.dataset.url, title: b.dataset.title }).catch(() => {}));
    }
  }
  if (navigator.clipboard) {
    for (const b of document.querySelectorAll(".copy-feed")) {
      b.hidden = false;
      b.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(b.dataset.copy);
          b.textContent = "Copied";
        } catch {
          // Copying can be refused; select the address so the reader can copy it themselves.
          const code = b.parentElement.querySelector("code");
          getSelection().selectAllChildren(code);
          b.textContent = "Selected";
        }
        setTimeout(() => (b.textContent = "Copy"), 2000);
      });
    }
  }
})();
