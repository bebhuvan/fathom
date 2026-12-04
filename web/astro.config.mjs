// @ts-check
import { defineConfig } from "astro/config";

export default defineConfig({
  site: process.env["SITE_URL"] ?? "https://fathom.bebhuvan.com",
  output: "static",
  trailingSlash: "always",
  build: {
    format: "directory",
    // Every stylesheet is a file, so the Content-Security-Policy can forbid inline styles.
    inlineStylesheets: "never",
    assets: "_astro",
  },
  // Static output means no prefetch script and no client router: pages are plain HTML.
  prefetch: false,
  devToolbar: { enabled: false },
});
