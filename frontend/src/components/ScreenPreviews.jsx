import { useQueries, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import TvStage from '../menu/TvStage';

// Beside the menu editor: each of the shop's screens, drawn the way the TV
// draws it, stacked one above the other. Each screen's settings and slides
// come from the server (backend playback.build), but the menu inside is
// built here from the editor's own copy, so a tap shows at once, before
// the server has even answered.

// The same rules as backend menu.public_menu: hidden sections and items
// left out, coming soon wins over sold out, and sold-out items taken off
// when the shop chooses that.
// The shop's clock: weekday (0 = Monday) and "HH:MM" in its time zone.
function shopNow(tz) {
  try {
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: tz, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(new Date()).map((x) => [x.type, x.value]));
    return { day: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].indexOf(p.weekday), hhmm: `${p.hour}:${p.minute}` };
  } catch { return null; }
}

// The same rule as backend schedule.in_window.
function inWindow(s, now) {
  if (!now) return true;
  if (s.days?.length && !s.days.includes(now.day)) return false;
  const { start_time: a, end_time: b } = s;
  if (a && b) return a <= b ? (now.hhmm >= a && now.hhmm < b) : (now.hhmm >= a || now.hhmm < b);
  if (a) return now.hhmm >= a;
  if (b) return now.hhmm < b;
  return true;
}

export function customerMenu(menu) {
  const hideSold = menu.store.sold_out_display === 'hide';
  const calories = menu.store.show_calories !== false;
  const now = shopNow(menu.store.timezone);
  const sections = menu.sections.filter((s) => !s.is_hidden && inWindow(s, now)).map((s) => ({
    id: s.id, name: s.name, description: s.description, name_alt: s.name_alt, description_alt: s.description_alt,
    items: s.items.flatMap((i) => {
      const soon = !!i.is_coming_soon;
      const sold = !soon && (i.is_sold_out || i.square_sold_out);
      if (i.is_hidden || (hideSold && sold)) return [];
      // What customers see it contains: the owner's ticks and Square's (menu.customer_allergens).
      const allergens = [...i.allergens, ...(i.square_allergens || []).filter((a) => !i.allergens.includes(a))];
      return [{ id: i.id, name: i.name, description: i.description, prices: i.prices, tags: i.tags, allergens,
        is_featured: i.is_featured, is_sold_out: sold, is_coming_soon: soon, calories: calories ? i.calories : null,
        photo: i.photo, name_alt: i.name_alt, description_alt: i.description_alt }];
    }),
  }));
  const st = menu.store;
  return { store: { name: st.name, theme: st.theme, logo: st.logo, sold_out_display: st.sold_out_display, alt_language: st.alt_language }, sections };
}

// For a shop with no screens yet: a tall screen showing everything.
const SAMPLE_SCREEN = { name: 'A tall screen', orientation: 'portrait', rotate: 0, layout: 'featured', columns: 0,
  section_ids: null, show_descriptions: true, show_header: true, page_seconds: 12, display: null };

function aspectOf(screen, reported) {
  return screen.display?.aspect
    || (reported ? reported.width / reported.height : null)
    || (screen.orientation === 'portrait' || [90, 270].includes(screen.rotate) ? 9 / 16 : 16 / 9);
}

export default function ScreenPreviews({ menu }) {
  const { data: screens } = useQuery({ queryKey: ['screens'], queryFn: api.screens, staleTime: 30_000 });
  const previews = useQueries({
    queries: (screens || []).map((s) => ({
      queryKey: ['preview', s.id], queryFn: () => api.screenPreview(s.id), refetchInterval: 30_000,
    })),
  });
  const live = customerMenu(menu);

  const frames = screens?.length
    ? screens.map((s, n) => {
      const p = previews[n]?.data;
      const screen = p?.screen || s;
      const wanted = screen.section_ids ? new Set(screen.section_ids) : null;
      return {
        key: s.id, name: s.name, online: s.online, to: `/app/screens/${s.id}`, aspect: aspectOf(screen, s.reported),
        // A screen at another location shows that location's marks, from
        // the server; the main location's come from the editor at once.
        payload: p && { screen, slides: p.slides, qr_url: p.qr_url,
          menu: s.location_id ? p.menu : { ...live, sections: wanted ? live.sections.filter((x) => wanted.has(x.id)) : live.sections } },
      };
    })
    : screens ? [{ key: 'sample', name: SAMPLE_SCREEN.name, sample: true, aspect: 9 / 16,
      payload: { screen: SAMPLE_SCREEN, slides: [], menu: live } }] : [];

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xs uppercase tracking-widest font-bold text-muted">On your screens</h2>
        <p className="text-xs text-muted mt-0.5">Live: changes show here as you make them.</p>
      </div>
      {frames.map((f) => (
        <figure key={f.key} className="m-0">
          <figcaption className="flex items-center gap-2 text-sm font-semibold mb-1.5">
            {!f.sample && <span aria-hidden className={`w-2 h-2 rounded-full ${f.online ? 'bg-ok' : 'bg-line'}`} />}
            <span className="flex-1 min-w-0 truncate">{f.name}</span>
            {f.to && <Link to={f.to} className="text-xs font-normal text-ink-soft underline">Settings</Link>}
          </figcaption>
          <div className="mx-auto rounded-lg overflow-hidden border-[5px] border-[#111] bg-black shadow-md"
            style={{ aspectRatio: String(f.aspect), width: f.aspect >= 1 ? '100%' : `min(100%, ${Math.round(420 * f.aspect)}px)` }}>
            {f.payload ? <TvStage payload={f.payload} /> : null}
          </div>
          {f.sample && (
            <p className="text-xs text-muted mt-1.5">
              How a tall screen would show it. <Link to="/app/screens" className="underline">Add a screen</Link> to see yours, with its own settings.
            </p>
          )}
        </figure>
      ))}
    </div>
  );
}
