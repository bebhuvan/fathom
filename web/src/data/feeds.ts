// Builds the Atom feed and the sitemap as text. Pure: takes the collection, returns XML.
import { site } from "../site.config.ts";
import type { Collection } from "./collection.ts";
import { stripCitations } from "../components/vocabulary.ts";

const abs = (path: string) => new URL(path, site.url).href;

export function escapeXml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
}

export function atomFeed(collection: Collection): string {
  const entries = collection.objects
    .slice()
    .sort((a, b) => b.drawer.date.localeCompare(a.drawer.date) || a.id.localeCompare(b.id))
    .slice(0, 50);
  const updated = entries[0]?.drawer.date ?? collection.latest.date;
  const items = entries.map((o) => {
    const s = o.sounding;
    const url = abs(`/objects/${o.id}/`);
    const credits = s.sources.map((src) => src.source_name).join(", ");
    return `  <entry>
    <id>${escapeXml(url)}</id>
    <title>${escapeXml(`${s.headline} (${s.accession_id})`)}</title>
    <link rel="alternate" type="text/html" href="${escapeXml(url)}"/>
    <published>${o.drawer.date}</published>
    <updated>${o.drawer.date}</updated>
    <category term="${escapeXml(s.catalogue_class)}"/>
    <summary type="text">${escapeXml(`${stripCitations(s.claim)} Tripwire: ${s.tripwire.condition}. Sources: ${credits}.`)}</summary>
  </entry>`;
  });
  return `<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en-IN">
  <id>${escapeXml(abs("/"))}</id>
  <title>${escapeXml(site.name)}</title>
  <subtitle>${escapeXml(site.tagline)}</subtitle>
  <link rel="self" type="application/atom+xml" href="${escapeXml(abs("/feed.xml"))}"/>
  <link rel="alternate" type="text/html" href="${escapeXml(abs("/"))}"/>
  <updated>${updated}</updated>
  <author><name>${escapeXml(site.name)}</name></author>
${items.join("\n")}
</feed>
`;
}

export function sitePaths(collection: Collection): Array<{ path: string; lastmod: string }> {
  return [
    { path: "/", lastmod: collection.latest.date },
    { path: "/threads/", lastmod: collection.latest.date },
    { path: "/drawers/", lastmod: collection.latest.date },
    ...collection.drawers.map((d) => ({ path: `/drawers/${d.code}/`, lastmod: d.date })),
    ...collection.objects.map((o) => ({ path: `/objects/${o.id}/`, lastmod: o.drawer.date })),
    ...collection.threads.map((t) => ({ path: `/threads/${t.thread.slug}/`, lastmod: t.thread.updated_at })),
  ];
}

export function sitemap(collection: Collection): string {
  const urls = sitePaths(collection).map(
    (p) => `  <url><loc>${escapeXml(abs(p.path))}</loc><lastmod>${p.lastmod}</lastmod></url>`,
  );
  return `<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.join("\n")}
</urlset>
`;
}
