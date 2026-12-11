// Builds the Atom feed and the sitemap as text. Pure: takes the collection, returns XML.
import { site } from "../site.config.ts";
import type { Collection } from "./collection.ts";
import { stripCitations, subjectName } from "../components/vocabulary.ts";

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
  const entries = collection.stories
    .filter((s) => s.repeatOf === null)
    .sort((a, b) => b.edition.date.localeCompare(a.edition.date) || a.id.localeCompare(b.id))
    .slice(0, 50);
  const updated = entries[0]?.edition.date ?? collection.latest.date;
  const items = entries.map((story) => {
    const s = story.sounding;
    const url = abs(`/stories/${story.id}/`);
    const credits = s.sources.map((src) => src.source_name).join(", ");
    return `  <entry>
    <id>${escapeXml(url)}</id>
    <title>${escapeXml(s.headline)}</title>
    <link rel="alternate" type="text/html" href="${escapeXml(url)}"/>
    <published>${story.edition.date}</published>
    <updated>${story.edition.date}</updated>
    <category term="${escapeXml(subjectName(s.catalogue_class))}"/>
    <summary type="text">${escapeXml(`${stripCitations(s.claim)} What would prove us wrong: ${s.tripwire.condition}. Sources: ${credits}.`)}</summary>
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
  <author><name>${escapeXml(site.owner.name)}</name><uri>${escapeXml(site.owner.url)}</uri></author>
  <rights>${escapeXml(site.name)}'s own words: ${escapeXml(site.licence.name)} (${escapeXml(site.licence.url)}). Quoted and linked work belongs to its authors.</rights>
${items.join("\n")}
</feed>
`;
}

export function sitePaths(collection: Collection): Array<{ path: string; lastmod: string }> {
  return [
    { path: "/", lastmod: collection.latest.date },
    { path: "/new/", lastmod: collection.logUpdated.slice(0, 10) || collection.latest.date },
    { path: "/notes/", lastmod: collection.notes[0]?.published_at ?? collection.latest.date },
    { path: "/questions/", lastmod: collection.latest.date },
    { path: "/connections/", lastmod: collection.latest.date },
    { path: "/tests/", lastmod: collection.latest.date },
    { path: "/research/", lastmod: collection.latest.date },
    { path: "/editions/", lastmod: collection.latest.date },
    { path: "/about/", lastmod: collection.latest.date },
    { path: "/rss/", lastmod: collection.latest.date },
    ...collection.editions.map((e) => ({ path: `/editions/${e.code}/`, lastmod: e.date })),
    ...collection.topics.map((t) => ({ path: `/topics/${t.slug}/`, lastmod: collection.latest.date })),
    ...collection.stories
      .filter((s) => s.repeatOf === null)
      .map((s) => ({ path: `/stories/${s.id}/`, lastmod: s.edition.date })),
    ...collection.questions.map((q) => ({
      path: `/questions/${q.thread.slug}/`,
      lastmod: q.thread.updated_at,
    })),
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
