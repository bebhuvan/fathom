// v24 mock-up: the slim bar appears once the masthead has scrolled away, and on the home page it
// shows which speed you are in. Without this script the bar simply never appears; nothing breaks.
(() => {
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
