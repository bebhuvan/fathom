// schema.org data for search engines. Pure functions that return plain objects; the page frame
// writes each one as its own JSON-LD block.
// Stories are NewsArticle; ongoing questions, topics and issues are CollectionPage. We do not use
// ClaimReview: it is meant for rating someone else's claim, and our stories are our own claims.
import { site } from "../site.config.ts";
import type { Edition, Question, Story, Topic } from "./collection.ts";
import { issueName, readableReference, stripCitations } from "../components/vocabulary.ts";

export type JsonLd = Record<string, unknown>;

const abs = (path: string) => new URL(path, site.url).href;

export function publisher(): JsonLd {
  return {
    "@type": "Organization",
    "@id": abs("/#publisher"),
    name: site.name,
    url: abs("/"),
    email: site.owner.email,
    founder: { "@type": "Person", name: site.owner.name, url: site.owner.url },
    logo: { "@type": "ImageObject", url: abs("/icons/icon-512.png"), width: 512, height: 512 },
  };
}

/** The site itself, with the search box search engines can show, and who publishes it. */
export function website(): JsonLd {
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
        potentialAction: {
          "@type": "SearchAction",
          target: { "@type": "EntryPoint", urlTemplate: `${abs("/search/")}?q={search_term_string}` },
          "query-input": "required name=search_term_string",
        },
      },
      publisher(),
    ],
  };
}

/** Where a page sits, for the trail search engines show under its title. Home is implied first. */
export function breadcrumbs(trail: Array<[name: string, path: string]>): JsonLd {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [["Home", "/"] as const, ...trail].map(([name, path], i) => ({
      "@type": "ListItem",
      position: i + 1,
      name,
      item: abs(path),
    })),
  };
}

export function issuePage(edition: Edition, path: string): JsonLd {
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: issueName(edition.number),
    dateCreated: edition.date,
    inLanguage: site.locale,
    isPartOf: { "@id": abs("/#website") },
    hasPart: edition.stories.map((s) => ({ "@type": "NewsArticle", "@id": abs(`/stories/${s.id}/`) })),
  };
}

export function storyArticle(story: Story): JsonLd {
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
    image: [abs("/og-story.png")],
    license: site.licence.url,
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

export function questionPage(question: Question): JsonLd {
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

export function topicPage(topic: Topic, questions: Question[]): JsonLd {
  const path = `/topics/${topic.slug}/`;
  return {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "@id": abs(path),
    url: abs(path),
    name: topic.title,
    description: topic.subtitle,
    inLanguage: site.locale,
    publisher: publisher(),
    hasPart: questions.map((q) => ({
      "@type": "CollectionPage",
      "@id": abs(`/questions/${q.thread.slug}/`),
    })),
  };
}
