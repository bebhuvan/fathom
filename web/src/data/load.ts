// Reads the pipeline's JSON files from disk, validates each one, and builds the collection once per
// build. Any file that is missing or does not match the schema stops the build with its path.
import { readFile, readdir } from "node:fs/promises";
import { join, resolve } from "node:path";
import type { z } from "astro/zod";
import { site } from "../site.config.ts";
import { buildCollection, type Collection, type EditionInput } from "./collection.ts";
import {
  editionFile,
  fieldGuidesFile,
  needsEyeFile,
  networkFile,
  notesFile,
  streamFile,
  threadsFile,
} from "./schema.ts";
import { typesetStrings } from "./typeset.ts";

async function readJson<T extends z.ZodType>(path: string, schema: T): Promise<z.infer<T>> {
  const text = await readFile(path, "utf8");
  const result = schema.safeParse(JSON.parse(text));
  if (!result.success) {
    const problems = result.error.issues
      .slice(0, 8)
      .map((issue) => `  ${issue.path.join(".")}: ${issue.message}`)
      .join("\n");
    throw new Error(`Pipeline file ${path} does not match the site's schema:\n${problems}`);
  }
  // Curly quotes are set here, once, so every page and feed shows the same text.
  return typesetStrings(result.data);
}

export async function loadCollection(dataDir: string): Promise<Collection> {
  const dir = resolve(dataDir);
  const editions: EditionInput[] = [];
  const latestPath = join(dir, "latest_edition.json");
  editions.push({ file: await readJson(latestPath, editionFile), origin: "latest", path: latestPath });
  const latestSlug = editions[0]?.file.edition_slug;
  const archiveDir = join(dir, "editions");
  for (const name of (await readdir(archiveDir)).filter((n: string) => n.endsWith(".json")).sort()) {
    const path = join(archiveDir, name);
    // An archived copy of the edition that latest_edition.json already holds is an older snapshot
    // of the same drawer; the latest file supersedes it, so it is not read at all.
    const peek: unknown = JSON.parse(await readFile(path, "utf8"));
    if (
      typeof peek === "object" &&
      peek !== null &&
      "edition_slug" in peek &&
      peek.edition_slug === latestSlug
    ) {
      console.warn(`[fathom] ${path} is superseded by latest_edition.json (same edition); skipped`);
      continue;
    }
    editions.push({ file: await readJson(path, editionFile), origin: "archive", path });
  }
  const notesPath = join(dir, "notes.json");
  let notesData: Awaited<ReturnType<typeof readJson<typeof notesFile>>> | undefined;
  try {
    notesData = await readJson(notesPath, notesFile);
  } catch (err) {
    if ((err as NodeJS.ErrnoException)?.code !== "ENOENT") throw err;
  }
  const collection = buildCollection({
    editions,
    threads: (await readJson(join(dir, "threads.json"), threadsFile)).threads,
    network: await readJson(join(dir, "network.json"), networkFile),
    guides: await readJson(join(dir, "field_guides.json"), fieldGuidesFile),
    needsEye: await readJson(join(dir, "needs_eye_queue.json"), needsEyeFile),
    stream: await readJson(join(dir, "stream.json"), streamFile),
    ...(notesData ? { notes: notesData } : {}),
  });
  for (const warning of collection.warnings) {
    console.warn(`[fathom] fix in the pipeline: ${warning}`);
  }
  for (const note of collection.quarantine) {
    console.warn(`[fathom] left out of the site: ${note.where}: ${note.what} (${note.why})`);
  }
  return collection;
}

let cached: Promise<Collection> | undefined;

/** The collection for this build, loaded once and shared by every page. */
export function getCollection(): Promise<Collection> {
  cached ??= loadCollection(site.dataDir);
  return cached;
}
