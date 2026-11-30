import type { APIRoute } from "astro";
import { getCollection } from "../data/load.ts";
import { searchDocuments } from "../data/search.ts";

export const GET: APIRoute = async () =>
  new Response(JSON.stringify(searchDocuments(await getCollection())), {
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
