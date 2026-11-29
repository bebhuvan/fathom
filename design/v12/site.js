"use strict";
/* Shared helpers for every v12 page: escaping, the wordmark swap, light/dark, pedigree marks,
   tripwire glyphs and the thread ruler. No third-party code. */
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safe = u => /^https?:\/\//.test(u) ? u : "#";
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const dParse = s => { const [y, m, d] = s.split("-").map(Number); return Date.UTC(y, (m || 1) - 1, d || 1); };
const dShort = s => { const [, m, d] = s.split("-").map(Number); return `${d} ${MON[m - 1]}`; };
const dLong = s => { const [y, m, d] = s.split("-").map(Number); return d ? `${d} ${MON[m - 1]} ${y}` : `${MON[m - 1]} ${y}`; };

/* ---------- the name is not settled: ?name=safina or ?name=periplus previews the others ---------- */
const NAMES = { fathom: "Fathom", safina: "Safina", periplus: "Periplus" };
const siteName = (() => { try { return NAMES[new URLSearchParams(location.search).get("name")] || "Fathom"; } catch { return "Fathom"; } })();
function applyName() {
  document.querySelectorAll("[data-name]").forEach(e => { e.textContent = siteName; });
  document.title = document.title.replace("Fathom", siteName);
  if (siteName !== "Fathom") document.querySelectorAll("a[href$='.html']").forEach(a => { a.href += "?name=" + siteName.toLowerCase(); });
}

/* ---------- light and dark: follows the system until the reader chooses ---------- */
function setupTheme() {
  const root = document.documentElement, btn = document.querySelector(".theme");
  let saved = null; try { saved = localStorage.getItem("fathom-theme"); } catch { }
  if (saved) root.dataset.theme = saved;
  const isDark = () => root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const label = () => { if (btn) { btn.querySelector("span").textContent = isDark() ? "Light" : "Dark"; btn.setAttribute("aria-label", isDark() ? "Switch to light" : "Switch to dark"); } };
  label();
  btn?.addEventListener("click", () => { root.dataset.theme = isDark() ? "light" : "dark"; try { localStorage.setItem("fathom-theme", root.dataset.theme); } catch { } label(); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", label);
}

/* ---------- pedigree: where a source sits, from the pipeline's own tiers ---------- */
const PED = {
  CENTRAL_BANK: ["Central bank", "inst", `<rect x="1.5" y="1.5" width="8" height="8" fill="currentColor"/>`],
  WORKING_PAPER: ["Research paper", "inst", `<path d="M5.5 1 L10 9.5 H1Z" fill="currentColor"/>`],
  ANALYST_DESK: ["Analyst", "inst", `<path d="M5.5 .8 L10.2 5.5 L5.5 10.2 L.8 5.5Z" fill="currentColor"/>`],
  INDIE_BLOG: ["Independent writer", "writer", `<circle cx="5.5" cy="5.5" r="4.4" fill="currentColor"/>`],
  INDIE_ESSAY: ["Essayist", "writer", `<circle cx="5.5" cy="5.5" r="3.7" fill="none" stroke="currentColor" stroke-width="1.6"/>`],
};
const pedMark = p => `<svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">${PED[p][2]}</svg>`;
const ped = (p, extra = "") => `<span class="ped">${pedMark(p)}${esc(PED[p][0])}${extra}</span>`;

/* ---------- citations: [2][3] becomes a quiet superscript that points at the margin ---------- */
const cites = t => esc(t).replace(/(\S+)\s*((?:\[\d+\])+)([.,;:]?)/g, (_, w, g, p) => {
  const ns = [...g.matchAll(/\d+/g)].map(m => m[0]);
  return `<span class="cg">${w}<sup class="n" data-n="${ns.join(" ")}">${ns.join(",")}</sup>${p}</span>`;
});

/* ---------- tripwire glyph: a wire between two posts ---------- */
const STATES = { hold: "Holding", strain: "Strained", trip: "Tripped", retired: "Retired" };
function wire(state = "hold", w = 30) {
  const h = 14, y = 7, a = 3, b = w - 3, m = (a + b) / 2;
  const col = { hold: "var(--hold)", strain: "var(--strain)", trip: "var(--trip)", retired: "var(--ink-4)" }[state];
  const posts = `<path d="M${a} 2.5 V11.5 M${b} 2.5 V11.5" stroke="${col}" stroke-width="1.6"/>`;
  const line = {
    hold: `<path d="M${a} ${y} H${b}" stroke="${col}" stroke-width="1.6"/>`,
    strain: `<path d="M${a} ${y} L${m + 3} ${y + 4.5} L${b} ${y}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round"/>`,
    trip: `<path d="M${a} ${y} L${m - 4} ${y + 2} M${m + 4} ${y - 2} L${b} ${y}" fill="none" stroke="${col}" stroke-width="1.6" stroke-linecap="round"/>`,
    retired: `<path d="M${a} ${y} H${b}" stroke="${col}" stroke-width="1.4" stroke-dasharray="2 2.5"/>`,
  }[state];
  return `<svg class="wire" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">${posts}${line}</svg>`;
}

/* ---------- the thread ruler: months since the thread began, today at the end.
   Thin ticks = changes recorded (illustrative until the thread store exists).
   Numbered dots = the sources quoted on this leaf, at their real publication dates. ---------- */
function knots(s, from, to) {
  let r = s.knots * 131 + s.id.length; const rnd = () => ((r = (r * 1664525 + 1013904223) >>> 0) / 4294967296);
  const a = dParse(s.since + "-01");
  return Array.from({ length: s.knots - 1 }, () => a + rnd() * (to - a - 9 * 864e5)).sort((p, q) => p - q);
}
function ruler(s, { from, to, numbered = true, labels = true } = {}) {
  to = to ?? dParse(ED.today); from = from ?? dParse(s.since + "-01");
  const X = t => ((t - from) / (to - from) * 100).toFixed(2);
  const start = dParse(s.since + "-01");
  let h = `<div class="rl${numbered ? "" : " mini"}" role="img" aria-label="${esc(s.thread)}: ${s.knots} changes recorded since ${dLong(s.since)} (illustrative); sources quoted here dated ${s.src.map(x => dLong(x.date)).join(", ")}">`;
  h += `<i class="base" style="left:${X(start)}%"></i>`;
  // month ticks; label January and every quarter
  const d0 = new Date(from), months = [];
  for (let y = d0.getUTCFullYear(), m = d0.getUTCMonth(); ; m++) { const t = Date.UTC(y, m, 1); if (t > to) break; if (t >= from) months.push(t); }
  months.forEach(t => { const m = new Date(t).getUTCMonth(), y = new Date(t).getUTCFullYear();
    const lab = labels && (m % 3 === 0) && (to - t) > 25 * 864e5;
    h += `<i class="mt${t < start ? " pre" : ""}${lab ? " q" : ""}" style="left:${X(t)}%">${lab ? `<span>${m === 0 ? y : MON[m]}${m === 0 ? "" : ""}</span>` : ""}</i>`; });
  knots(s, from, to).forEach((t, i) => { h += `<i class="k" style="left:${X(t)}%;--i:${i}"></i>`; });
  let last = -99, up = false;
  [...s.src].sort((p, q) => dParse(p.date) - dParse(q.date)).forEach((x, i) => {
    if (dParse(x.date) < from) return;
    const xp = +X(dParse(x.date)); up = numbered && xp - last < 3.2 && !up; last = xp;
    h += numbered ? `<b class="d${up ? " up" : ""}" data-n="${x.n}" style="left:${xp}%;--i:${i}" title="${esc(x.who)}, ${dLong(x.date)}">${x.n}</b>`
      : `<b class="d" style="left:${X(dParse(x.date))}%;--i:${i}"></b>`;
  });
  h += `<i class="now"><span>${numbered ? "Today" : ""}</span></i></div>`;
  return h;
}

/* reveal things once, as they scroll into view */
function reveal(sel, cls = "in", threshold = .25) {
  const els = document.querySelectorAll(sel);
  if (!("IntersectionObserver" in window)) { els.forEach(e => e.classList.add(cls)); return; }
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add(cls); io.unobserve(e.target); } }), { threshold });
  els.forEach(e => io.observe(e));
}
document.addEventListener("click", e => { if (e.target.closest('a[href="#"]')) e.preventDefault(); });
