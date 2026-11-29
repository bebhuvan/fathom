// schema.org data for search engines. Pure functions that return plain objects.
// We use NewsArticle for objects and CollectionPage for threads and drawers. We do not use
// ClaimReview: it is meant for rating someone else's claim, and our objects are our own claims.
import { site } from "../site.config.ts";
import type { CatalogueObject, Drawer, ThreadEntry } from "./collection.ts";
import { stripCitations } from "../components/vocabulary.ts";

const abs = (path: string) => new URL(path, site.url).href;

export function publisher() {
  return {
    "@type": "Organization",
    "@id": abs("/#publisher"),
    name: site.name,
    url: abs("/"),
    logo: { "@type": "ImageObject", url: abs("/icons/icon-512.png"), width: 512, height: 512 },
  };
}

export function websiteGraph(drawer: Drawer) {
  return {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "WebSite",
        "@id": abs("/#website"),
        name: site.name,
        url: abs("/"),
        description: site.description,
        inLanguage: site.locale,
        publisher: { "@id": abs("/#publisher") },
      },
      publisher(),
      drawerPage(drawer, "/"),
    ],
  };
}

export function drawerPage(drawer: Drawer, path: string) {
  return {
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: `Drawer ${drawer.code}`,
    dateCreated: drawer.date,
    isPartOf: { "@id": abs("/#website") },
    hasPart: drawer.objects.map((o) => ({ "@type": "NewsArticle", "@id": abs(`/objects/${o.id}/`) })),
  };
}

export function objectArticle(object: CatalogueObject) {
  const s = object.sounding;
  const path = `/objects/${object.id}/`;
  return {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    "@id": abs(path),
    mainEntityOfPage: abs(path),
    url: abs(path),
    headline: s.headline,
    description: stripCitations(s.claim),
    abstract: stripCitations(s.claim),
    identifier: s.accession_id,
    datePublished: object.drawer.date,
    dateModified: object.drawer.date,
    inLanguage: site.locale,
    image: [abs("/og.png")],
    author: { "@id": abs("/#publisher") },
    publisher: publisher(),
    isPartOf: { "@type": "CollectionPage", "@id": abs(`/drawers/${object.drawer.code}/`) },
    citation: s.sources.map((src) => ({
      "@type": "CreativeWork",
      name: src.title,
      url: src.url,
      datePublished: src.published_at,
      publisher: { "@type": "Organization", name: src.source_name },
    })),
  };
}

export function threadPage(entry: ThreadEntry) {
  const path = `/threads/${entry.thread.slug}/`;
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: entry.thread.question,
    description: entry.thread.story_so_far || entry.thread.question,
    dateCreated: entry.thread.started_at,
    dateModified: entry.thread.updated_at,
    inLanguage: site.locale,
    publisher: publisher(),
    hasPart: entry.objects.map((o) => ({ "@type": "NewsArticle", "@id": abs(`/objects/${o.id}/`) })),
  };
}
