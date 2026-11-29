import type { APIRoute } from "astro";
import { getCollection } from "../data/load.ts";
import { sitemap } from "../data/feeds.ts";

export const GET: APIRoute = async () =>
  new Response(sitemap(await getCollection()), {
    headers: { "Content-Type": "application/xml; charset=utf-8" },
  });
