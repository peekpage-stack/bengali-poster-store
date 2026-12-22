/**
 * Dynamic Build-Time Sitemap Generator (customer-frontend only)
 * -------------------------------------------------------------
 * Fetches active, published products from the existing public Django API
 * and generates a spec-compliant XML sitemap in customer-frontend/public/sitemap.xml
 * (automatically copied to dist/sitemap.xml by Vite).
 *
 * Usage:
 *   node scripts/generate-sitemap.mjs
 *   VITE_SITE_URL=https://your-real-domain.com node scripts/generate-sitemap.mjs
 *
 * Notes:
 * - Zero external dependencies (uses Node.js built-in fetch & fs).
 * - Uses only <loc> and genuine <lastmod> (omits changefreq & priority).
 * - Automatically writes a <sitemapindex> if URLs exceed 50,000 or 50 MB.
 * - Fails with a non-zero exit code if the public API cannot be reached
 *   (pass --allow-static-fallback only if you intentionally want an offline build).
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_ROOT = path.resolve(__dirname, '..');
const PUBLIC_DIR = path.join(FRONTEND_ROOT, 'public');

const MAX_URLS_PER_SITEMAP = 50000;
const MAX_BYTES_PER_SITEMAP = 50 * 1024 * 1024;
const PLACEHOLDER_ORIGIN = 'https://YOURDOMAIN.com';
const ALLOW_STATIC_FALLBACK = process.argv.includes('--allow-static-fallback');

// Only verified public, indexable routes from src/App.jsx
// Excludes redirects (/about, /contact) and all private/auth/cart/checkout/order routes.
const STATIC_PUBLIC_ROUTES = [
  '/',
  '/shop',
  '/collections',
  '/about-us',
  '/contact-us',
  '/faqs',
  '/shipping-policy',
  '/return-refund-policy',
  '/privacy-policy',
  '/terms-and-conditions',
];

const EXCLUDED_PATH_PREFIXES = [
  '/admin',
  '/api',
  '/account',
  '/cart',
  '/checkout',
  '/login',
  '/register',
  '/forgot-password',
  '/reset-password',
  '/my-orders',
  '/order-confirmation',
  '/order-tracking',
  '/wishlist',
  '/guardian-verify',
  '/guardian-verification',
];

function parseEnvFile(filePath) {
  const values = {};
  if (!fs.existsSync(filePath)) return values;
  const content = fs.readFileSync(filePath, 'utf8');
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const eqIdx = line.indexOf('=');
    if (eqIdx === -1) continue;
    const key = line.slice(0, eqIdx).trim();
    let val = line.slice(eqIdx + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    values[key] = val;
  }
  return values;
}

function loadConfig() {
  const envFromFiles = {
    ...parseEnvFile(path.join(FRONTEND_ROOT, '.env')),
    ...parseEnvFile(path.join(FRONTEND_ROOT, '.env.local')),
    ...parseEnvFile(path.join(FRONTEND_ROOT, '.env.production')),
    ...parseEnvFile(path.join(FRONTEND_ROOT, '.env.production.local')),
  };
  const get = (key) => (process.env[key] || envFromFiles[key] || '').trim();

  const rawSiteUrl = get('VITE_SITE_URL');
  let siteOrigin = PLACEHOLDER_ORIGIN;
  let usingPlaceholder = true;

  if (rawSiteUrl) {
    let parsed;
    try {
      parsed = new URL(rawSiteUrl);
    } catch {
      throw new Error(`Invalid VITE_SITE_URL: "${rawSiteUrl}". Provide a valid origin such as https://example.com`);
    }
    const hostname = parsed.hostname.toLowerCase();
    if (hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '::1') {
      throw new Error(
        `Refusing to generate sitemap with localhost URL ("${rawSiteUrl}"). Set VITE_SITE_URL to your HTTPS production domain.`
      );
    }
    // Canonical HTTPS origin, no trailing slash
    parsed.protocol = 'https:';
    siteOrigin = `${parsed.protocol}//${parsed.host}`.replace(/\/+$/, '');
    usingPlaceholder = false;
  }

  const apiBaseUrl = (get('VITE_API_URL') || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');
  return { siteOrigin, usingPlaceholder, apiBaseUrl };
}

function escapeXml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

function formatLastMod(rawDate) {
  if (!rawDate) return null;
  const parsed = new Date(rawDate);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toISOString().slice(0, 10);
}

function slugifyCategory(name) {
  return String(name || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

function isExcludedPath(urlPath) {
  const normalized = urlPath.toLowerCase();
  return EXCLUDED_PATH_PREFIXES.some(
    (prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`)
  );
}

async function fetchAllActiveProducts(apiBaseUrl) {
  const products = [];
  const seenIds = new Set();
  let nextUrl = `${apiBaseUrl}/products/?page_size=100`;
  let pageCount = 0;
  const maxPages = 1000;

  while (nextUrl && pageCount < maxPages) {
    pageCount += 1;
    const response = await fetch(nextUrl, {
      headers: { Accept: 'application/json' },
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) {
      throw new Error(`Public product API returned HTTP ${response.status} for ${nextUrl}`);
    }
    const data = await response.json();
    const list = Array.isArray(data)
      ? data
      : Array.isArray(data?.results)
      ? data.results
      : null;
    if (!list) {
      throw new Error(`Unexpected response shape from ${nextUrl} (expected array or paginated { results }).`);
    }

    for (const item of list) {
      const id = Number(item?.id);
      if (!Number.isInteger(id) || id <= 0 || seenIds.has(id)) continue;
      if (item.is_active === false || item.is_archived === true) continue;
      seenIds.add(id);
      products.push(item);
    }

    if (data && typeof data.next === 'string' && data.next.trim()) {
      nextUrl = data.next.trim();
    } else {
      nextUrl = null;
    }
  }

  if (pageCount >= maxPages) {
    throw new Error('Pagination safety cap reached while fetching products for sitemap.');
  }

  return products;
}

function buildUrlsetXml(entries) {
  const lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ];
  for (const entry of entries) {
    lines.push('  <url>');
    lines.push(`    <loc>${escapeXml(entry.loc)}</loc>`);
    if (entry.lastmod) {
      lines.push(`    <lastmod>${escapeXml(entry.lastmod)}</lastmod>`);
    }
    lines.push('  </url>');
  }
  lines.push('</urlset>');
  return `${lines.join('\n')}\n`;
}

function buildSitemapIndexXml(sitemapUrls) {
  const lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ];
  for (const item of sitemapUrls) {
    lines.push('  <sitemap>');
    lines.push(`    <loc>${escapeXml(item.loc)}</loc>`);
    if (item.lastmod) {
      lines.push(`    <lastmod>${escapeXml(item.lastmod)}</lastmod>`);
    }
    lines.push('  </sitemap>');
  }
  lines.push('</sitemapindex>');
  return `${lines.join('\n')}\n`;
}

function chunkEntries(entries) {
  const chunks = [];
  let current = [];
  let currentBytes = 200; // XML wrapper overhead

  for (const entry of entries) {
    const entryBytes = Buffer.byteLength(
      `  <url>\n    <loc>${escapeXml(entry.loc)}</loc>\n${entry.lastmod ? `    <lastmod>${entry.lastmod}</lastmod>\n` : ''}  </url>\n`,
      'utf8'
    );
    if (
      current.length > 0 &&
      (current.length >= MAX_URLS_PER_SITEMAP || currentBytes + entryBytes > MAX_BYTES_PER_SITEMAP)
    ) {
      chunks.push(current);
      current = [];
      currentBytes = 200;
    }
    current.push(entry);
    currentBytes += entryBytes;
  }
  if (current.length > 0) chunks.push(current);
  return chunks;
}

function cleanupOldChunkFiles() {
  if (!fs.existsSync(PUBLIC_DIR)) return;
  for (const name of fs.readdirSync(PUBLIC_DIR)) {
    if (/^sitemap-\d+\.xml$/.test(name)) {
      fs.unlinkSync(path.join(PUBLIC_DIR, name));
    }
  }
}

async function main() {
  const { siteOrigin, usingPlaceholder, apiBaseUrl } = loadConfig();

  if (usingPlaceholder) {
    console.warn(
      `[sitemap] WARNING: VITE_SITE_URL is not set. Using documented placeholder "${PLACEHOLDER_ORIGIN}". Set VITE_SITE_URL to your real HTTPS domain before production deploy.`
    );
  }

  let products = [];
  try {
    products = await fetchAllActiveProducts(apiBaseUrl);
  } catch (err) {
    if (!ALLOW_STATIC_FALLBACK) {
      console.error(`[sitemap] ERROR: Failed to fetch active products from ${apiBaseUrl}/products/: ${err.message}`);
      console.error('[sitemap] Aborting build so an incomplete sitemap is not silently published.');
      console.error('[sitemap] Start the Django API or pass --allow-static-fallback only for intentional offline builds.');
      process.exitCode = 1;
      return;
    }
    console.warn(`[sitemap] WARNING (--allow-static-fallback): Product API unavailable (${err.message}). Generating static-only sitemap WITHOUT product URLs.`);
  }

  const seenLocs = new Set();
  const entries = [];

  const addEntry = (routePath, lastmod = null) => {
    const cleanPath = (routePath.startsWith('/') ? routePath : `/${routePath}`).split('?')[0].split('#')[0];
    if (isExcludedPath(cleanPath)) return;
    const normalizedPath = cleanPath === '/' ? '/' : cleanPath.replace(/\/+$/, '');
    const loc = `${siteOrigin}${normalizedPath}`;
    if (seenLocs.has(loc)) return;
    seenLocs.add(loc);
    entries.push({ loc, lastmod: formatLastMod(lastmod) });
  };

  // 1. Static verified public routes
  for (const route of STATIC_PUBLIC_ROUTES) {
    addEntry(route);
  }

  // 2. Dynamic collection URLs matching src/services/api.js buildCollections()
  const collectionLastMod = new Map();
  for (const product of products) {
    const slug = slugifyCategory(product.category);
    if (!slug) continue;
    const mod = formatLastMod(product.updated_at || product.created_at);
    const prev = collectionLastMod.get(slug);
    if (mod && (!prev || mod > prev)) {
      collectionLastMod.set(slug, mod);
    } else if (!collectionLastMod.has(slug)) {
      collectionLastMod.set(slug, null);
    }
  }
  for (const [slug, lastmod] of collectionLastMod.entries()) {
    addEntry(`/collections/${slug}`, lastmod);
  }

  // 3. Dynamic active product URLs matching React Router /product/:id
  for (const product of products) {
    addEntry(`/product/${Number(product.id)}`, product.updated_at || product.created_at);
  }

  fs.mkdirSync(PUBLIC_DIR, { recursive: true });
  cleanupOldChunkFiles();

  const chunks = chunkEntries(entries);
  if (chunks.length <= 1) {
    const xml = buildUrlsetXml(entries);
    const outPath = path.join(PUBLIC_DIR, 'sitemap.xml');
    fs.writeFileSync(outPath, xml, 'utf8');
    console.log(
      `[sitemap] Wrote ${entries.length} URL(s) (${products.length} product(s), ${collectionLastMod.size} collection(s)) to ${path.relative(FRONTEND_ROOT, outPath)}`
    );
  } else {
    const indexItems = [];
    chunks.forEach((chunk, idx) => {
      const fileName = `sitemap-${idx + 1}.xml`;
      const xml = buildUrlsetXml(chunk);
      fs.writeFileSync(path.join(PUBLIC_DIR, fileName), xml, 'utf8');
      const latest = chunk.map((e) => e.lastmod).filter(Boolean).sort().pop() || null;
      indexItems.push({ loc: `${siteOrigin}/${fileName}`, lastmod: latest });
    });
    const indexXml = buildSitemapIndexXml(indexItems);
    fs.writeFileSync(path.join(PUBLIC_DIR, 'sitemap.xml'), indexXml, 'utf8');
    console.log(
      `[sitemap] Wrote sitemap index with ${chunks.length} files (${entries.length} total URLs) to public/sitemap.xml`
    );
  }
}

main().catch((err) => {
  console.error(`[sitemap] ERROR: ${err.message}`);
  process.exitCode = 1;
});
