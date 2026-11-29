// schema.org data for search engines. Pure functions that return plain objects.
// Stories are NewsArticle; ongoing questions and editions are CollectionPage. We do not use
// ClaimReview: it is meant for rating someone else's claim, and our stories are our own claims.
import { site } from "../site.config.ts";
import type { Edition, Question, Story } from "./collection.ts";
import { editionName, readableReference, stripCitations } from "../components/vocabulary.ts";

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

export function websiteGraph(edition: Edition) {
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
      editionPage(edition, "/"),
    ],
  };
}

export function editionPage(edition: Edition, path: string) {
  return {
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: editionName(edition.number),
    dateCreated: edition.date,
    isPartOf: { "@id": abs("/#website") },
    hasPart: edition.stories.map((s) => ({ "@type": "NewsArticle", "@id": abs(`/stories/${s.id}/`) })),
  };
}

export function storyArticle(story: Story) {
  const s = story.sounding;
  const path = `/stories/${story.id}/`;
  return {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    "@id": abs(path),
    mainEntityOfPage: abs(path),
    url: abs(path),
    headline: s.headline,
    description: stripCitations(s.claim),
    abstract: stripCitations(s.claim),
    identifier: readableReference(s.accession_id),
    datePublished: story.edition.date,
    dateModified: story.edition.date,
    inLanguage: site.locale,
    image: [abs("/og.png")],
    author: { "@id": abs("/#publisher") },
    publisher: publisher(),
    isPartOf: { "@type": "CollectionPage", "@id": abs(`/editions/${story.edition.code}/`) },
    citation: s.sources.map((src) => ({
      "@type": "CreativeWork",
      name: src.title,
      url: src.url,
      datePublished: src.published_at,
      publisher: { "@type": "Organization", name: src.source_name },
    })),
  };
}

export function questionPage(question: Question) {
  const path = `/questions/${question.thread.slug}/`;
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: question.thread.question,
    description: question.thread.story_so_far || question.thread.question,
    dateCreated: question.thread.started_at,
    dateModified: question.thread.updated_at,
    inLanguage: site.locale,
    publisher: publisher(),
    hasPart: question.stories.map((s) => ({ "@type": "NewsArticle", "@id": abs(`/stories/${s.id}/`) })),
  };
}
