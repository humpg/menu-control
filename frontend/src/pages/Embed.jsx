import { useEffect, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import WebMenu from '../menu/WebMenu';
import { FONTS } from '../menu/theme';

// The website menu, two ways:
//   /embed/menu/<public id>   inside a shop's own site, via /embed.js (or
//                             a plain iframe). The only page other sites
//                             may frame (see backend main.py).
//   /m/<public id>            the same menu as a page of its own, for a QR
//                             code on the counter or a link in a bio.
// Either way it re-checks every 30 s, so a sold-out switch reaches the
// website as it reaches the TV. It stores nothing in the browser: inside
// someone else's site, storage is often blocked outright.
const POLL_MS = 30_000;
const HEX = /^#[0-9A-Fa-f]{6}$/;

export function optionsFrom(params) {
  const theme = {};
  for (const k of ['accent', 'primary', 'background', 'text']) {
    const v = params.get(k);
    if (v && HEX.test(v)) theme[k] = v;
  }
  for (const k of ['heading_font', 'body_font']) {
    const v = params.get(k);
    if (v && FONTS[v]) theme[k] = v;
  }
  const cols = Number(params.get('columns'));
  const section = Number(params.get('section'));
  const allergens = params.get('allergens');
  return {
    theme,
    sectionId: Number.isInteger(section) && section > 0 ? section : null,
    featuredOnly: params.get('featured') === '1',
    maxColumns: [1, 2, 3].includes(cols) ? cols : 3,
    descriptions: params.get('descriptions') !== '0',
    allergens: ['show', 'filter'].includes(allergens) ? allergens : 'off',
    heading: params.get('heading') === '1',
    transparent: params.get('transparent') === '1',
    photos: params.get('photos') !== '0',
    lang: params.get('lang') === 'alt' ? 'alt' : 'primary',
  };
}

function useLiveMenu(publicId) {
  const [menu, setMenu] = useState(null);
  const [missing, setMissing] = useState(false);
  const etag = useRef(null);
  useEffect(() => {
    let stop = false;
    let timer = null;
    const tick = async () => {
      try {
        const headers = etag.current ? { 'If-None-Match': etag.current } : {};
        const r = await fetch(`/api/public/menu/${encodeURIComponent(publicId)}`, { headers, cache: 'no-store' });
        if (r.status === 404) { setMissing(true); return; }
        if (r.status === 200) {
          etag.current = r.headers.get('ETag');
          setMenu(await r.json());
        }
      } catch { /* keep what's showing; try again next round */ }
      if (!stop) timer = setTimeout(tick, POLL_MS);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [publicId]);
  return { menu, missing };
}

export function EmbedMenu() {
  const { publicId } = useParams();
  const [params] = useSearchParams();
  const options = optionsFrom(params);
  const { menu, missing } = useLiveMenu(publicId);
  const box = useRef(null);

  useEffect(() => {
    const bg = options.transparent ? 'transparent' : (menu ? 'var(--mb-bg)' : 'transparent');
    document.documentElement.style.background = 'transparent';
    document.body.style.background = bg;
    document.body.style.margin = '0';
    if (menu) document.title = `${menu.store.name} menu`;
  }, [menu, options.transparent]);

  // Tell the page around us how tall we are, so /embed.js can size the
  // frame to fit. Tagged with this frame's id: a page with two menus on it
  // must not size one by the other.
  const eid = params.get('eid');
  useEffect(() => {
    const el = box.current;
    if (!el || !eid || window.parent === window) return undefined;
    const post = () => window.parent.postMessage(
      { source: 'menuboard-embed', eid, height: Math.ceil(el.getBoundingClientRect().height) }, '*');
    const ro = new ResizeObserver(post);
    ro.observe(el);
    post();
    return () => ro.disconnect();
  }, [eid, menu]);

  return (
    <div ref={box}>
      {missing ? (
        <p style={{ fontFamily: 'system-ui, sans-serif', color: '#666', padding: 12 }}>This menu isn't available.</p>
      ) : menu ? (
        <>
          <WebMenu menu={menu} options={options} />
          <Credit transparent={options.transparent} />
        </>
      ) : <div style={{ minHeight: 120 }} />}
    </div>
  );
}

export function MenuPage() {
  const { publicId } = useParams();
  const { menu, missing } = useLiveMenu(publicId);
  useEffect(() => {
    if (menu) {
      document.title = `${menu.store.name} — menu`;
      document.body.style.background = menu.store.theme.background || '#FAFAF7';
    }
  }, [menu]);
  if (missing) return <p style={{ padding: 24 }}>This menu isn't available.</p>;
  if (!menu) return null;
  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: '8px 4px 32px' }}>
      <WebMenu menu={menu} options={{ heading: true, allergens: 'filter' }} />
      <Credit />
    </div>
  );
}

function Credit({ transparent }) {
  return (
    <div style={{ fontFamily: 'system-ui, sans-serif', fontSize: 11, color: '#8a8a8a', textAlign: 'right',
      padding: transparent ? '6px 0 0' : '0 1.25em 0.8em' }}>
      Made with Menu Control
    </div>
  );
}
