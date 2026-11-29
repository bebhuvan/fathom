import type { APIRoute } from "astro";
import { getCollection } from "../data/load.ts";
import { atomFeed } from "../data/feeds.ts";

export const GET: APIRoute = async () =>
  new Response(atomFeed(await getCollection()), {
    headers: { "Content-Type": "application/atom+xml; charset=utf-8" },
  });
