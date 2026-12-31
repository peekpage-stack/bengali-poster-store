import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

const SITE_NAME = 'PeekPage';
const DEFAULT_TITLE = 'PeekPage – Bengali Posters Online | Shop Beautiful Bengali Art';
const DEFAULT_DESCRIPTION =
  'Discover beautiful Bengali posters at PeekPage. Explore unique Bengali artwork, typography, cultural designs, and decorative posters with transparent India-wide shipping.';

function getSiteOrigin() {
  const envUrl = (import.meta.env.VITE_SITE_URL || '').trim().replace(/\/+$/, '');
  if (envUrl) return envUrl;
  return typeof window !== 'undefined' ? window.location.origin : '';
}

function toAbsoluteUrl(urlOrPath, origin) {
  if (!urlOrPath) return '';
  const str = String(urlOrPath).trim();
  if (/^https?:\/\//i.test(str)) return str;
  if (!origin) return str;
  return str.startsWith('/') ? `${origin}${str}` : `${origin}/${str}`;
}

function upsertMeta(selector, attrs) {
  let el = document.head.querySelector(selector);
  const created = !el;
  const prev = created
    ? null
    : Object.fromEntries(Object.keys(attrs).map((k) => [k, el.getAttribute(k)]));
  if (!el) {
    el = document.createElement('meta');
    document.head.appendChild(el);
  }
  Object.entries(attrs).forEach(([k, v]) => {
    if (v === null || v === undefined || v === '') el.removeAttribute(k);
    else el.setAttribute(k, String(v));
  });
  return () => {
    if (created) {
      el.remove();
    } else if (prev) {
      Object.entries(prev).forEach(([k, v]) => {
        if (v === null) el.removeAttribute(k);
        else el.setAttribute(k, v);
      });
    }
  };
}

/**
 * Reusable SEO metadata + deduplicated JSON-LD manager for PeekPage React SPA.
 * Cleans up injected JSON-LD scripts on unmount to avoid duplicate/conflicting schemas.
 */
export default function SeoHead({
  title = DEFAULT_TITLE,
  description = DEFAULT_DESCRIPTION,
  canonicalPath,
  image,
  ogType = 'website',
  robots = 'index, follow',
  schemas = [],
}) {
  const { pathname } = useLocation();
  const schemasJson = JSON.stringify(schemas || []);

  useEffect(() => {
    const origin = getSiteOrigin();
    const resolvedPath = canonicalPath || pathname || '/';
    const canonicalUrl = toAbsoluteUrl(resolvedPath, origin);
    const absImage = toAbsoluteUrl(image || '/logo.png', origin);
    const prevTitle = document.title;
    document.title = title;

    const cleanups = [
      upsertMeta('meta[name="description"]', { name: 'description', content: description }),
      upsertMeta('meta[name="robots"]', { name: 'robots', content: robots }),
      upsertMeta('meta[property="og:site_name"]', { property: 'og:site_name', content: SITE_NAME }),
      upsertMeta('meta[property="og:type"]', { property: 'og:type', content: ogType }),
      upsertMeta('meta[property="og:title"]', { property: 'og:title', content: title }),
      upsertMeta('meta[property="og:description"]', { property: 'og:description', content: description }),
      upsertMeta('meta[property="og:url"]', { property: 'og:url', content: canonicalUrl }),
      upsertMeta('meta[property="og:image"]', { property: 'og:image', content: absImage }),
      upsertMeta('meta[name="twitter:card"]', { name: 'twitter:card', content: absImage ? 'summary_large_image' : 'summary' }),
      upsertMeta('meta[name="twitter:title"]', { name: 'twitter:title', content: title }),
      upsertMeta('meta[name="twitter:description"]', { name: 'twitter:description', content: description }),
      upsertMeta('meta[name="twitter:image"]', { name: 'twitter:image', content: absImage }),
    ];

    let canonicalEl = document.head.querySelector('link[rel="canonical"]');
    const createdCanonical = !canonicalEl;
    const prevHref = canonicalEl?.getAttribute('href') || '';
    if (!canonicalEl) {
      canonicalEl = document.createElement('link');
      canonicalEl.setAttribute('rel', 'canonical');
      document.head.appendChild(canonicalEl);
    }
    canonicalEl.setAttribute('href', canonicalUrl);

    // Replace any previous PeekPage JSON-LD tags cleanly
    document.head
      .querySelectorAll('script[type="application/ld+json"][data-peekpage-seo="true"]')
      .forEach((node) => node.remove());

    let parsedSchemas;
    try {
      parsedSchemas = JSON.parse(schemasJson);
    } catch {
      parsedSchemas = [];
    }

    const injectedScripts = (Array.isArray(parsedSchemas) ? parsedSchemas : [])
      .filter((s) => s && typeof s === 'object')
      .map((schemaObj) => {
        const script = document.createElement('script');
        script.type = 'application/ld+json';
        script.setAttribute('data-peekpage-seo', 'true');
        script.textContent = JSON.stringify(schemaObj);
        document.head.appendChild(script);
        return script;
      });

    return () => {
      document.title = prevTitle;
      cleanups.forEach((fn) => fn());
      if (canonicalEl) {
        if (createdCanonical) canonicalEl.remove();
        else canonicalEl.setAttribute('href', prevHref);
      }
      injectedScripts.forEach((s) => s.remove());
    };
  }, [title, description, canonicalPath, pathname, image, ogType, robots, schemasJson]);

  return null;
}
