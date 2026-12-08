// Turns the art drawn by scripts/draw-logo.py (app icons and one social card per kind of page) into
// the PNGs in public/. Run after draw-logo.py: node scripts/make-images.mjs
// Uses sharp, which Astro already installs for its image tools (no extra dependency of ours).
import { mkdir, readdir, readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";

// sharp is Astro's own dependency, not ours, so resolve it from Astro's folder.
const fromAstro = createRequire(createRequire(import.meta.url).resolve("astro/package.json"));
const sharp = fromAstro("sharp");

const art = new URL("./art/", import.meta.url);
const files = (await readdir(art, { recursive: true })).filter((f) => f.endsWith(".svg"));
if (files.length === 0) throw new Error("No art in scripts/art/: run scripts/draw-logo.py first");
for (const file of files) {
  const out = new URL(`../public/${file.replace(/\.svg$/, ".png")}`, import.meta.url);
  await mkdir(new URL(".", out), { recursive: true });
  const svg = await readFile(new URL(file, art));
  await writeFile(out, await sharp(svg, { density: 72 }).png({ compressionLevel: 9 }).toBuffer());
}
console.log(`Wrote ${files.length} PNGs into public/: ${files.join(", ")}`);
