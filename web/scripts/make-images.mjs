// Draws the app icons and the social-card image from SVG, once, into public/.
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

const og = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630">
<rect width="1200" height="630" fill="#f2f3f6"/><rect x="40" y="40" width="1120" height="550" fill="#ffffff" stroke="#d9dbe2"/>
${bars(96, 110, 28, 56, 8)}
<text x="96" y="300" font-family="Helvetica, Arial, sans-serif" font-weight="700" font-size="120" fill="#15171c" letter-spacing="-4">${esc(name)}</text>
<text x="96" y="380" font-family="Helvetica, Arial, sans-serif" font-size="34" fill="#33363f">${esc(tagline)}</text>
<text x="96" y="530" font-family="monospace" font-size="24" fill="#5b5f6e">■ institutions  ▲ research  ◆ analysts  ● independent writers  ○ essayists</text>
</svg>`;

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
await writeFile(out("og.png"), await sharp(Buffer.from(og)).png().toBuffer());
console.log("Wrote public/icons/*.png and public/og.png");
