// Draws the app icons and the social-card images (one per kind of page) from SVG, once, into public/.
// Run again after changing the name in src/site.config.ts: node scripts/make-images.mjs
// Uses sharp, which Astro already installs for its image tools (no extra dependency of ours).
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";

// sharp is Astro's own dependency, not ours, so resolve it from Astro's folder.
const fromAstro = createRequire(createRequire(import.meta.url).resolve("astro/package.json"));
const sharp = fromAstro("sharp");

const config = await readFile(new URL("../src/site.config.ts", import.meta.url), "utf8");
const name = /name:\s*"([^"]+)"/.exec(config)?.[1];
const tagline = /tagline:\s*"([^"]+)"/.exec(config)?.[1];
if (!name || !tagline) throw new Error("Could not read name and tagline from src/site.config.ts");
/** @param {string} s */
const esc = (s) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;");

/** @param {number} x @param {number} y @param {number} w @param {number} h @param {number} gap */
const bars = (x, y, w, h, gap) =>
  ["#a6eacb", "#d6f0a0", "#d7caff", "#ffc6a0"]
    .map((fill, i) => `<rect x="${x + i * (w + gap)}" y="${y}" width="${w}" height="${h}" fill="${fill}"/>`)
    .join("");

/** @param {number} size @param {number} pad */
const icon = (size, pad) => {
  const inner = size - pad * 2;
  const w = inner / 4.6;
  const gap = (inner - w * 4) / 3;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><rect width="${size}" height="${size}" fill="#15171c"/>${bars(pad, pad + inner * 0.18, w, inner * 0.64, gap)}</svg>`;
};

/** One social card per kind of page: the name, what kind of page it is, and one line about it.
 * @param {string} kicker @param {string} line @param {string} foot */
const card = (kicker, line, foot) => `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630">
<rect width="1200" height="630" fill="#ffffff"/><rect y="560" width="1200" height="70" fill="#15171c"/>
${bars(96, 96, 28, 56, 8)}
<text x="96" y="230" font-family="monospace" font-size="26" fill="#5b5f6e" letter-spacing="2">${esc(kicker.toUpperCase())}</text>
<text x="92" y="350" font-family="Helvetica, Arial, sans-serif" font-weight="700" font-size="120" fill="#15171c" letter-spacing="-4">${esc(name)}</text>
<text x="96" y="430" font-family="Helvetica, Arial, sans-serif" font-size="34" fill="#33363f">${esc(line)}</text>
<text x="96" y="604" font-family="monospace" font-size="22" fill="#ffffff">${esc(foot)}</text>
</svg>`;
const marks = "■ institutions  ▲ research  ◆ analysts  ● writers  ○ essayists";
const cards = {
  "og.png": card("Today’s issue", tagline, marks),
  "og-story.png": card("A story", "In their words, with the test that would prove it wrong", marks),
  "og-question.png": card("A question we follow", "Every entry, what changed, and why", marks),
  "og-page.png": card(name, tagline, marks),
};

await mkdir(new URL("../public/icons/", import.meta.url), { recursive: true });
/** @param {string} p */
const out = (p) => new URL(`../public/${p}`, import.meta.url);
await sharp(Buffer.from(icon(192, 24)))
  .png()
  .toFile(out("icons/icon-192.png").pathname);
await sharp(Buffer.from(icon(512, 64)))
  .png()
  .toFile(out("icons/icon-512.png").pathname);
await sharp(Buffer.from(icon(512, 120)))
  .png()
  .toFile(out("icons/icon-maskable-512.png").pathname);
await sharp(Buffer.from(icon(180, 22)))
  .png()
  .toFile(out("icons/apple-touch-icon.png").pathname);
for (const [file, svg] of Object.entries(cards)) {
  await writeFile(out(file), await sharp(Buffer.from(svg)).png().toBuffer());
}
console.log(`Wrote public/icons/*.png and public/${Object.keys(cards).join(", public/")}`);
