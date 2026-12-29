import { useEffect, useState } from 'react';
import TvStage from '../menu/TvStage';
import WebMenu from '../menu/WebMenu';
import StaffScreen, { STATUS } from './StaffScreen';

// The live demo on the front page and on /square: the sample shops
// (backend app/sample.py), drawn by the same TV, website and staff-phone
// code shops get. Taps on the demo phone change the demo TV and website
// beside it, in this browser only: nothing is saved.
// The demo menus are short, so the demo TV uses larger text, as an owner
// would for a short menu seen from across a room.
const DEMO_SCREEN = { orientation: 'portrait', rotate: 0, layout: 'featured', columns: 1, section_ids: null,
  show_descriptions: true, show_header: true, page_seconds: 3600, display: { text_scale: 1.4 } };

const HINT = 'Try it: mark a special sold out, tap ⋯ for Coming soon and Hide, or + Add a new one, and watch the in-store menu and the website change together.';

// What the public pages ask the server once: whether sign-up needs a code,
// whether Square can be connected yet, and the sample shops with their menus.
export function useSite() {
  const [info, setInfo] = useState(null);
  const [shops, setShops] = useState([]);
  useEffect(() => {
    let stop = false;
    (async () => {
      try {
        const got = await fetch('/api/site-info').then((r) => r.json());
        if (stop) return;
        setInfo(got);
        const list = got.samples?.length ? got.samples
          : got.sample_menu_id ? [{ key: 'ice_cream', label: 'Ice cream shop', menu_id: got.sample_menu_id }] : [];
        const menus = await Promise.all(list.map((s) => fetch(`/api/public/menu/${s.menu_id}`).then((r) => (r.ok ? r.json() : null)).catch(() => null)));
        if (!stop) setShops(list.map((s, i) => ({ ...s, menu: menus[i] })).filter((s) => s.menu));
      } catch { /* the demo is a bonus; the pages work without it */ }
    })();
    return () => { stop = true; };
  }, []);
  return { info, shops, setShops };
}

// What customers see: hidden items come off the TV and the website.
export const shownTo = (menu) => menu && { ...menu, sections: menu.sections.map((s) => ({ ...s, items: s.items.filter((i) => !i.is_hidden) })) };

// One device in the demo, with what it is written above it.
function Device({ label, note, className = '', children }) {
  return (
    <figure className={`m-0 flex flex-col items-center ${className}`}>
      <figcaption className="text-xs sm:text-sm font-semibold mb-2 text-center">
        {label}{note && <span className="hidden sm:inline font-normal text-muted"> · {note}</span>}
      </figcaption>
      {children}
    </figure>
  );
}

// The phone that runs both, beside the in-store menu, with the website
// below; each labeled above. The phone and TV are sized from one height
// (--demo-h), so on a phone they shrink together instead of stacking.
export default function LiveDemo({ shops, setShops, hint = HINT }) {
  const [active, setActive] = useState(null);
  const [lastTap, setLastTap] = useState(null);
  const shop = shops.find((s) => s.key === active) || shops[0];
  const menu = shop?.menu;
  if (!menu) return null;
  const shown = shownTo(menu);
  const choose = (key) => { setActive(key); setLastTap(null); };
  const tap = (item, fields) => {
    setShops((list) => list.map((s) => (s.key !== shop.key ? s : {
      ...s, menu: { ...s.menu, sections: s.menu.sections.map((sec) => ({ ...sec, items: sec.items.map((i) => (i.id === item.id ? { ...i, ...fields } : i)) })) },
    })));
    const what = 'status' in fields
      ? `${item.name} is now ${fields.status === 'available' ? 'on the menu' : STATUS[fields.status].label.toLowerCase()}`
      : `${item.name} is ${fields.is_featured ? 'now featured' : 'no longer featured'}`;
    setLastTap(`${what}. Watch the in-store menu and the website.`);
  };
  const add = (section, f) => {
    const item = { id: `demo-${Date.now()}`, name: f.name, description: null, tags: [], allergens: f.allergens,
      prices: f.price == null ? [] : [{ label: '', amount: f.price }], is_featured: f.is_featured,
      is_sold_out: false, is_coming_soon: f.status === 'coming_soon', is_hidden: false };
    setShops((list) => list.map((s) => (s.key !== shop.key ? s : {
      ...s, menu: { ...s.menu, sections: s.menu.sections.map((sec) => (sec.id === section.id ? { ...sec, items: [...sec.items, item] } : sec)) },
    })));
    setLastTap(`${f.name} is on the menu. Watch the in-store menu and the website.`);
  };

  return (
    <>
      {shops.length > 1 && (
        <div className="flex flex-wrap justify-center gap-2 px-4 pb-4" role="group" aria-label="Pick a demo shop">
          {shops.map((s) => (
            <button key={s.key} type="button" onClick={() => choose(s.key)} aria-pressed={s.key === shop.key}
              className={`px-4 py-2 rounded-full text-sm font-semibold border ${s.key === shop.key ? 'bg-ink text-white border-ink' : 'bg-white text-ink-soft border-line'}`}>
              {s.label}
            </button>
          ))}
        </div>
      )}
      <section className="px-3 sm:px-4 pb-12">
        <div className="flex justify-center items-start gap-2 sm:gap-8 [--demo-h:clamp(240px,80vw,600px)]">
          <Device label="Your team’s phone" note="runs both" className="w-[calc(var(--demo-h)*0.53)]">
            <div className="rounded-[1.6rem] sm:rounded-[2.2rem] border-[6px] sm:border-[10px] border-[#111] bg-paper shadow-xl overflow-hidden"
              style={{ height: 'calc(var(--demo-h) * 0.92)', width: 'calc(var(--demo-h) * 0.53)' }}>
              <div className="h-full overflow-y-auto">
                <StaffScreen key={shop.key} menu={menu} onChange={tap} onAdd={add} canAdd preview compact />
              </div>
            </div>
          </Device>
          <Device label="Your in-store menu" className="w-[calc(var(--demo-h)*9/16)]">
            <div className="rounded-[14px] overflow-hidden border-[6px] sm:border-[8px] border-[#111] shadow-xl bg-black"
              style={{ height: 'var(--demo-h)', width: 'calc(var(--demo-h) * 9 / 16)' }}>
              <TvStage key={shop.key} payload={{ screen: DEMO_SCREEN, menu: shown, slides: [] }} />
            </div>
          </Device>
        </div>
        <p className="text-center text-sm text-ink-soft mt-5 min-h-6" aria-live="polite">{lastTap || hint}</p>
        <Device label="Your website" className="mt-8 mx-auto w-full max-w-3xl">
          <div className="w-full rounded-xl border border-line shadow-xl bg-white overflow-hidden flex flex-col max-h-[min(600px,125vw)]">
            <div aria-hidden className="flex items-center gap-1.5 px-3 py-2 border-b border-line bg-paper shrink-0">
              <span className="w-2.5 h-2.5 rounded-full bg-line" /><span className="w-2.5 h-2.5 rounded-full bg-line" /><span className="w-2.5 h-2.5 rounded-full bg-line" />
              <span className="ml-2 flex-1 truncate rounded-md bg-white border border-line px-2 py-0.5 text-[11px] text-muted">yourshop.com/menu</span>
            </div>
            <div className="flex-1 overflow-y-auto">
              <WebMenu key={shop.key} menu={shown} options={{ heading: true, allergens: 'off', maxColumns: 2 }} />
            </div>
          </div>
        </Device>
        <p className="text-center text-xs text-muted mt-3">Made-up shops. Taps on the phone change this demo only.</p>
      </section>
    </>
  );
}
