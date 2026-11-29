import type { APIRoute } from "astro";
import { site } from "../site.config.ts";

export const GET: APIRoute = () =>
  new Response(
    `User-agent: *\nAllow: /\nDisallow: /offline/\n\nSitemap: ${new URL("/sitemap.xml", site.url).href}\n`,
    {
      headers: { "Content-Type": "text/plain; charset=utf-8" },
    },
  );
