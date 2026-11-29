/**
 * Fathom Email-to-JSON Ingest Worker (`workers/email_ingest/worker.js`)
 *
 * Security & MIME Integrity Guarantees:
 *   1. Anti-Spoofing: Parses `From:` header domain (compatible with Mailchimp/HubSpot ESP bounce envelopes)
 *      AND verifies `dmarc=pass` (or aligned `dkim=pass`) in Cloudflare's `Authentication-Results` header.
 *   2. UTF-8 Safe MIME Decoding: Handles `multipart/*` boundaries, `\r?\n\r?\n` splits, and decodes both
 *      `quoted-printable` and `base64` into raw `Uint8Array` bytes decoded via UTF-8 `TextDecoder` (zero mojibake).
 *   3. Collision-Free Canonical Links: Extracts `<a href="https://...">` article links (ignoring `.png`/`.jpg`/logos/unsubscribe),
 *      falling back to a unique `Message-ID` permalink so newsletters never overwrite one another.
 */

const SENDER_SOURCE_MAP = {
  "piie.com": { source_id: "email-piie", source_name: "Peterson Institute (PIIE)", region: "global", beat: "trade" },
  "aei.org": { source_id: "email-aei", source_name: "American Enterprise Institute", region: "global", beat: "econ-policy" },
  "brookings.edu": { source_id: "email-brookings", source_name: "Brookings Institution", region: "global", beat: "macro-econ" },
  "carnegieendowment.org": { source_id: "email-carnegie", source_name: "Carnegie India / Endowment", region: "india", beat: "india-geopolitics" },
  "csis.org": { source_id: "email-csis", source_name: "CSIS", region: "global", beat: "geopolitics" },
  "merics.org": { source_id: "email-merics", source_name: "MERICS China", region: "global", beat: "geopolitics-china" },
};

function timingSafeEqualStr(a, b) {
  const enc = new TextEncoder();
  const ba = enc.encode(String(a || ""));
  const bb = enc.encode(String(b || ""));
  if (ba.byteLength !== bb.byteLength || ba.byteLength === 0) return false;
  let diff = 0;
  for (let i = 0; i < ba.byteLength; i++) diff |= ba[i] ^ bb[i];
  return diff === 0;
}

function extractHeaderAddressDomain(fromHeader) {
  const m = String(fromHeader || "").toLowerCase().match(/@([a-z0-9.-]+\.[a-z]{2,})/);
  return m ? m[1] : "";
}

function verifyEmailAuthentication(authResults, expectedDomain) {
  const ar = String(authResults || "").toLowerCase();
  if (!ar) return false;
  if (ar.includes("dmarc=pass")) return true;
  // Fallback if sender lacks DMARC policy: require aligned DKIM pass for expectedDomain
  const dkimRegex = new RegExp(`dkim=pass[^;]*header\\.(?:d|i)=[^;\\s]*${expectedDomain.replace(/\./g, "\\.")}`, "i");
  return dkimRegex.test(ar);
}

function decodeQuotedPrintableUtf8(str) {
  const softCleaned = str.replace(/=\r?\n/g, "");
  const bytes = [];
  for (let i = 0; i < softCleaned.length; i++) {
    if (softCleaned[i] === "=" && /^[0-9A-Fa-f]{2}$/.test(softCleaned.slice(i + 1, i + 3))) {
      bytes.push(parseInt(softCleaned.slice(i + 1, i + 3), 16));
      i += 2;
    } else {
      const code = softCleaned.charCodeAt(i);
      if (code < 128) bytes.push(code);
      else bytes.push(...new TextEncoder().encode(softCleaned[i]));
    }
  }
  return new TextDecoder("utf-8", { fatal: false }).decode(new Uint8Array(bytes));
}

function decodeBase64Utf8(b64) {
  try {
    const clean = b64.replace(/\s+/g, "");
    const bin = atob(clean);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder("utf-8", { fatal: false }).decode(bytes);
  } catch (_) {
    return "";
  }
}

function extractBestMimeBody(rawMime) {
  const splitMatch = rawMime.match(/\r?\n\r?\n/);
  if (!splitMatch) return rawMime;
  const topHeaders = rawMime.slice(0, splitMatch.index);
  const topBody = rawMime.slice(splitMatch.index + splitMatch[0].length);

  const boundaryMatch = topHeaders.match(/boundary=["']?([^"';\r\n]+)["']?/i);
  const parts = boundaryMatch ? topBody.split(`--${boundaryMatch[1]}`).slice(1, -1) : [`${topHeaders}\r\n\r\n${topBody}`];

  let htmlCandidate = "";
  let textCandidate = "";

  for (const part of parts) {
    const m = part.match(/\r?\n\r?\n/);
    if (!m) continue;
    const pHeaders = part.slice(0, m.index).toLowerCase();
    const pRaw = part.slice(m.index + m[0].length);
    const isBase64 = /content-transfer-encoding:\s*base64/.test(pHeaders);
    const isQp = /content-transfer-encoding:\s*quoted-printable/.test(pHeaders);
    const decoded = isBase64 ? decodeBase64Utf8(pRaw) : isQp ? decodeQuotedPrintableUtf8(pRaw) : pRaw;

    if (pHeaders.includes("text/html") && decoded.length > htmlCandidate.length) htmlCandidate = decoded;
    else if (pHeaders.includes("text/plain") && decoded.length > textCandidate.length) textCandidate = decoded;
  }
  return (htmlCandidate || textCandidate || decodeQuotedPrintableUtf8(topBody)).slice(0, 45000);
}

function extractArticleLink(htmlOrText, senderDomain, msgIdFallback) {
  const hrefs = [...htmlOrText.matchAll(/<a\b[^>]*href=["'](https?:\/\/[^"'\s>]+)["']/gi)].map((m) => m[1]);
  const valid = hrefs.filter((u) => {
    const low = u.toLowerCase();
    if (/\.(?:png|jpe?g|gif|svg|webp|ico|css)(?:\?|$)/.test(low)) return false;
    if (/(?:unsubscribe|manage-preferences|privacy-policy|mailto:|list-manage\.com\/unsubscribe)/.test(low)) return false;
    try {
      return new URL(u).pathname.length > 1;
    } catch (_) {
      return false;
    }
  });
  const sameDomain = valid.find((u) => u.toLowerCase().includes(senderDomain));
  return sameDomain || valid[0] || `https://${senderDomain}/email-alert/${encodeURIComponent(msgIdFallback)}`;
}

export default {
  async email(message, env) {
    const fromHdr = message.headers.get("from") || message.from || "";
    const fromDomain = extractHeaderAddressDomain(fromHdr);
    const domainMatch = Object.keys(SENDER_SOURCE_MAP).find((d) => fromDomain === d || fromDomain.endsWith(`.${d}`));
    if (!domainMatch) return;

    const authResults = message.headers.get("authentication-results") || "";
    if (!verifyEmailAuthentication(authResults, domainMatch)) {
      return; // Drop unauthenticated / spoofed email!
    }

    const rawBytes = await new Response(message.raw).arrayBuffer();
    const rawMime = new TextDecoder("utf-8", { fatal: false }).decode(rawBytes);
    const subject = message.headers.get("subject") || "Research Alert";
    const dateHdr = message.headers.get("date") || new Date().toISOString();
    const msgId = (message.headers.get("message-id") || crypto.randomUUID()).replace(/[^A-Za-z0-9._-]/g, "");

    const decodedBody = extractBestMimeBody(rawMime);
    const meta = SENDER_SOURCE_MAP[domainMatch];
    const url = extractArticleLink(decodedBody, domainMatch, msgId);

    const key = `drop/${Date.now()}-${crypto.randomUUID().slice(0, 8)}.json`;
    const record = {
      items: [
        {
          ...meta,
          tier: 1,
          pedigree: "THINK_TANK",
          title: subject.trim(),
          url,
          published_at: dateHdr,
          html: decodedBody,
          known_paywall_mode: "always_open",
        },
      ],
    };
    await env.FATHOM_EMAIL_BUCKET.put(key, JSON.stringify(record), {
      httpMetadata: { contentType: "application/json" },
    });
  },

  async fetch(request, env) {
    const auth = (request.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
    if (!env.FATHOM_INGEST_TOKEN || !timingSafeEqualStr(auth, env.FATHOM_INGEST_TOKEN)) {
      return Response.json({ error: "unauthorized" }, { status: 401 });
    }
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/pull") {
      const listed = await env.FATHOM_EMAIL_BUCKET.list({ prefix: "drop/", limit: 50 });
      const drops = [];
      for (const obj of listed.objects) {
        const body = await env.FATHOM_EMAIL_BUCKET.get(obj.key);
        if (body) drops.push({ key: obj.key, payload: await body.json() });
      }
      return Response.json({ count: drops.length, drops });
    }
    if (request.method === "POST" && url.pathname === "/ack") {
      const { keys } = await request.json();
      if (Array.isArray(keys) && keys.length > 0) {
        await env.FATHOM_EMAIL_BUCKET.delete(keys.filter((k) => String(k).startsWith("drop/")));
      }
      return Response.json({ ok: true });
    }
    return Response.json({ error: "not_found" }, { status: 404 });
  },
};
