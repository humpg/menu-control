import { useMemo, useState } from 'react';
import { ALLERGENS } from '../lib/api';

// The staff phone screen: every item with one-tap Available / Sold out, a
// ⋯ for Coming soon and Hide, and a feature star; "Add" on each section
// when the owner allows it; and a short guide on first use. Used on the phone
// itself (pages/StaffPhone.jsx) and as the owner's preview of it on the
// Staff page, where `preview` keeps changes from saving.
const GUIDE_KEY = 'mb_staff_guide_seen';

export function StaffGuide({ onDone, compact = false, canAdd = false }) {
  return (
    <div className={`bg-white border border-line rounded-card ${compact ? 'p-3' : 'p-4'} space-y-3`}>
      <h2 className="font-bold">How this works</h2>
      <Step n={1} text="Something ran out? Tap its button. It turns orange and says Sold out.">
        <Demo status="sold_out" />
      </Step>
      <Step n={2} text="Back in stock? Tap it again. It goes back to Available.">
        <Demo />
      </Step>
      <Step n={3} text="Tap ⋯ for more. Coming soon puts it on the menu marked as on its way. Hide takes it off the menus until you tap it back on.">
        <Demo status="coming_soon" />
      </Step>
      <Step n={4} text="Tap the star to feature something. It's highlighted on the in-store menus and the website. Tap again to stop.">
        <Demo featured />
      </Step>
      {canAdd && (
        <Step n={5} text="Something new today? Tap Add beside a section, type the name and price, and it's on the menus straight away." />
      )}
      <p className="text-sm text-ink-soft">Changes show on the in-store menus within a few seconds, and on the website within half a minute. Nothing else on the menu can be changed from here.</p>
      {onDone && <button type="button" className="btn btn-primary w-full" onClick={onDone}>Got it</button>}
    </div>
  );
}

function Step({ n, text, children }) {
  return (
    <div className="flex gap-3 items-start">
      <span className="w-7 h-7 shrink-0 rounded-full bg-ink text-white text-sm font-bold flex items-center justify-center">{n}</span>
      <div className="flex-1 min-w-0 space-y-1.5">
        <p className="text-sm">{text}</p>
        {children}
      </div>
    </div>
  );
}

// What each state looks like, and what the main button does from it: one
// tap marks something sold out, and one tap brings anything back on.
export const STATUS = {
  available: { label: 'Available', short: 'On', next: 'sold_out', hint: 'available, tap when it runs out',
    cls: 'bg-white text-ink border-line', dot: 'bg-ok', row: '' },
  sold_out: { label: 'Sold out', short: 'Sold out', next: 'available', hint: 'sold out, tap when it’s back',
    cls: 'bg-warn text-white border-warn', dot: 'bg-white', row: 'bg-warn/[0.07] border-l-warn' },
  coming_soon: { label: 'Coming soon', short: 'Soon', next: 'available', hint: 'coming soon, tap when it’s here',
    cls: 'bg-soon text-white border-soon', dot: 'bg-white', row: 'bg-soon/[0.07] border-l-soon' },
  hidden: { label: 'Hidden', short: 'Hidden', next: 'available', hint: 'hidden from customers, tap to show it',
    cls: 'bg-paper text-muted border-line border-dashed', dot: 'bg-muted', row: 'bg-black/[0.03] border-l-muted' },
};
const CHOICES = [['available', 'Available'], ['sold_out', 'Sold out'], ['coming_soon', 'Coming soon'], ['hidden', 'Hide']];

export function statusOf(i) {
  if (i.is_hidden) return 'hidden';
  if (i.is_coming_soon) return 'coming_soon';
  if (i.is_sold_out) return 'sold_out';
  return 'available';
}

// The switches that go with a status, so a screen can update at once.
export function statusFields(status) {
  return { status, is_sold_out: status === 'sold_out', is_coming_soon: status === 'coming_soon', is_hidden: status === 'hidden' };
}

// A row exactly like the real ones, frozen in one state.
function Demo({ status = 'available', featured = false }) {
  const st = STATUS[status];
  return (
    <div aria-hidden className={`flex items-center gap-2 pl-2 pr-1.5 py-2 rounded-xl bg-white shadow-sm border border-line border-l-4 ${st.row || 'border-l-transparent'}`}>
      <Star on={featured} className="w-5 h-5" />
      <span className={`flex-1 text-sm font-semibold ${status === 'sold_out' ? 'line-through text-muted' : ''}`}>Vanilla</span>
      <span className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full text-xs font-bold border ${st.cls}`}>
        <span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />{st.label}
      </span>
      <Dots className="w-5 h-5 text-muted" />
    </div>
  );
}

function Star({ on, className = '' }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={`${className} ${on ? 'text-brand' : 'text-line'}`}>
      <path fill={on ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth={on ? 0 : 2} strokeLinejoin="round"
        d="M12 2.8l2.85 5.78 6.38.93-4.62 4.5 1.09 6.35L12 17.36 6.3 20.36l1.09-6.35-4.62-4.5 6.38-.93z" />
    </svg>
  );
}

function Dots({ className = '' }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={className}>
      <circle cx="5" cy="12" r="2" fill="currentColor" /><circle cx="12" cy="12" r="2" fill="currentColor" /><circle cx="19" cy="12" r="2" fill="currentColor" />
    </svg>
  );
}

const seen = {
  get: () => { try { return localStorage.getItem(GUIDE_KEY) === '1'; } catch { return false; } },
  set: () => { try { localStorage.setItem(GUIDE_KEY, '1'); } catch { /* private mode: shows each time */ } },
};

function tally(menu) {
  const n = { sold_out: 0, coming_soon: 0, hidden: 0 };
  for (const s of menu?.sections || []) for (const i of s.items) {
    const st = i.square_sold_out && statusOf(i) === 'available' ? 'sold_out' : statusOf(i);
    if (st in n) n[st] += 1;
  }
  return n;
}

// `compact` is for small demo frames (the front page): smaller type and
// buttons (“On” rather than “Available”), and no search box.
export default function StaffScreen({ menu, shopName, onChange, onAdd, canAdd, onLock, onLocation, error, preview = false, compact = false }) {
  const [query, setQuery] = useState('');
  const [guide, setGuide] = useState(() => !preview && !seen.get());
  const [open, setOpen] = useState(null);       // the item whose ⋯ choices are showing
  const [adding, setAdding] = useState(null);   // the section with the Add form open
  const allowAdd = !!onAdd && (canAdd ?? !!menu?.store?.can_add);
  const color = menu?.store?.color || menu?.store?.theme?.primary || '#1F2A44';

  const sections = useMemo(() => {
    if (!menu) return [];
    const q = query.trim().toLowerCase();
    return menu.sections.map((s) => ({ ...s, items: s.items.filter((i) => !q || i.name.toLowerCase().includes(q)) }))
      .filter((s) => s.items.length || (!q && allowAdd));
  }, [menu, query, allowAdd]);
  const setStatus = (i, status) => { setOpen(null); onChange(i, statusFields(status)); };
  const n = tally(menu);
  const c = compact;

  return (
    <div className={`min-h-full bg-[#F4F3EF] ${c ? 'pb-6' : 'pb-16'}`}>
      <header className="sticky top-0 z-10 shadow-sm" style={{ background: color }}>
        <div className={`flex items-center gap-3 text-white ${c ? 'px-2.5 pt-2 pb-1.5' : 'px-4 pt-3.5 pb-2.5'}`}>
          <div className="flex-1 min-w-0">
            <h1 className={`font-bold truncate leading-tight ${c ? 'text-[13px]' : 'text-lg'}`}>{menu?.store?.name || shopName}</h1>
            {menu?.locations?.length > 1 && onLocation ? (
              <select value={menu.location?.id} onChange={(e) => onLocation(Number(e.target.value))} aria-label="Which location you’re at"
                className="mt-0.5 bg-white/15 text-white text-xs font-semibold rounded-md px-1.5 py-0.5 border border-white/30">
                {menu.locations.map((l) => <option key={l.id} value={l.id} className="text-ink">At {l.name}</option>)}
              </select>
            ) : (
              <p className={`opacity-75 leading-tight ${c ? 'text-[9px]' : 'text-xs'}`}>Staff controls{menu?.locations?.length > 1 && menu.location ? ` · ${menu.location.name}` : ''}</p>
            )}
          </div>
          {!c && (
            <button type="button" className="text-sm font-semibold opacity-90 underline-offset-2 hover:underline" onClick={() => setGuide((g) => !g)} aria-expanded={guide}>
              {guide ? 'Hide help' : 'Help'}
            </button>
          )}
          {onLock && <button type="button" className="text-sm font-semibold opacity-90 underline-offset-2 hover:underline" onClick={onLock}>Lock</button>}
        </div>
        <div className={`bg-white/95 backdrop-blur ${c ? 'px-2 py-1.5' : 'px-4 py-2.5'} space-y-2`}>
          <div className={`flex flex-wrap ${c ? 'gap-1' : 'gap-1.5'}`} aria-live="polite">
            {n.sold_out + n.coming_soon + n.hidden === 0 && <Chip c={c} tone="bg-ok/10 text-ok" dot="bg-ok">Everything’s on</Chip>}
            {n.sold_out > 0 && <Chip c={c} tone="bg-warn/10 text-warn" dot="bg-warn">{n.sold_out} sold out</Chip>}
            {n.coming_soon > 0 && <Chip c={c} tone="bg-soon/10 text-soon" dot="bg-soon">{n.coming_soon} coming soon</Chip>}
            {n.hidden > 0 && <Chip c={c} tone="bg-black/5 text-muted" dot="bg-muted">{n.hidden} hidden</Chip>}
          </div>
          {!c && <input className="field" type="search" placeholder="Find an item" value={query} onChange={(e) => setQuery(e.target.value)} />}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        </div>
      </header>
      {guide && (
        <div className="px-4 mt-4">
          <StaffGuide canAdd={allowAdd} onDone={() => { seen.set(); setGuide(false); }} />
        </div>
      )}
      {!menu && !error && <p className="text-muted px-4 py-6">Loading…</p>}
      {sections.map((s) => (
        <section key={s.id} className={c ? 'mt-2.5 px-1.5' : 'mt-5 px-3'}>
          <div className={`flex items-center gap-2 ${c ? 'px-1 mb-1' : 'px-1 mb-2'}`}>
            <h2 className={`flex-1 min-w-0 truncate uppercase tracking-[0.14em] font-bold text-ink-soft ${c ? 'text-[9px]' : 'text-xs'}`}>
              {s.name} <span className="font-semibold text-muted tracking-normal">· {s.items.length}</span>
            </h2>
            {allowAdd && (
              <button type="button" onClick={() => setAdding(adding === s.id ? null : s.id)} aria-expanded={adding === s.id}
                className={`shrink-0 font-bold rounded-full border border-line bg-white text-ink ${c ? 'text-[9px] h-5 px-2' : 'text-xs h-8 px-3'}`}>
                {adding === s.id ? 'Close' : '+ Add'}
              </button>
            )}
          </div>
          {adding === s.id && (
            <AddForm compact={c} section={s} onCancel={() => setAdding(null)}
              onAdd={async (fields) => { await onAdd(s, fields); setAdding(null); }} />
          )}
          <ul className={c ? 'space-y-1' : 'space-y-1.5'}>
            {s.items.map((i) => {
              const status = statusOf(i);
              const st = STATUS[status];
              const squareOut = i.square_sold_out && status === 'available';
              const rowTone = squareOut ? STATUS.sold_out.row : st.row;
              return (
                <li key={i.id} className={`bg-white shadow-sm border border-line border-l-[3px] ${rowTone || 'border-l-transparent'} ${c ? 'rounded-lg pl-1 pr-0.5 py-1' : 'rounded-xl pl-2 pr-1 py-1.5'}`}>
                  <div className={`flex items-center ${c ? 'gap-1' : 'gap-2'}`}>
                    <button type="button" onClick={() => onChange(i, { is_featured: !i.is_featured })} aria-pressed={i.is_featured}
                      aria-label={`${i.is_featured ? 'Unfeature' : 'Feature'} ${i.name}`}
                      className={`shrink-0 flex items-center justify-center ${c ? 'w-4 h-6' : 'w-9 h-10'}`}>
                      <Star on={i.is_featured} className={c ? 'w-3.5 h-3.5' : 'w-6 h-6'} />
                    </button>
                    <span className={`flex-1 min-w-0 font-semibold break-words ${c ? 'text-[10px] sm:text-[11px] leading-tight' : 'text-[15px] leading-snug'} ${status === 'sold_out' || squareOut ? 'line-through text-muted' : status === 'hidden' ? 'text-muted' : 'text-ink'}`}>{i.name}</span>
                    {squareOut ? (
                      <span className={`shrink-0 text-center font-bold text-warn leading-tight ${c ? 'w-[2.8rem] text-[8px]' : 'w-[6.6rem] text-xs'}`}>
                        Sold out<br />in Square
                      </span>
                    ) : (
                      <button type="button" onClick={() => setStatus(i, st.next)} aria-label={`${i.name}: ${st.hint}`}
                        className={`shrink-0 inline-flex items-center justify-center font-bold border rounded-full whitespace-nowrap ${c ? 'w-[2.8rem] sm:w-[3.3rem] h-6 gap-1 text-[8.5px] sm:text-[9.5px]' : 'w-[6.6rem] h-10 gap-1.5 text-[12.5px] px-2'} ${st.cls}`}>
                        <span className={`shrink-0 rounded-full ${st.dot} ${c ? 'w-1 h-1' : 'w-1.5 h-1.5'}`} />
                        {c ? st.short : st.label}
                      </button>
                    )}
                    <button type="button" onClick={() => setOpen(open === i.id ? null : i.id)} aria-expanded={open === i.id}
                      aria-label={`More for ${i.name}: coming soon or hide`}
                      className={`shrink-0 flex items-center justify-center rounded-full text-ink-soft ${c ? 'w-4 h-6' : 'w-9 h-10'} ${open === i.id ? 'bg-black/5' : ''}`}>
                      <Dots className={c ? 'w-3 h-3' : 'w-5 h-5'} />
                    </button>
                  </div>
                  {open === i.id && (
                    <div role="group" aria-label={`${i.name} status`} className={`grid grid-cols-4 bg-[#F4F3EF] ${c ? 'gap-0.5 mt-1 p-0.5 rounded-md' : 'gap-1 mt-2 p-1 rounded-xl'}`}>
                      {CHOICES.map(([v, label]) => (
                        <button key={v} type="button" onClick={() => setStatus(i, v)} aria-pressed={status === v}
                          className={`font-semibold leading-tight ${c ? 'h-6 rounded text-[8px] px-0.5' : 'h-10 rounded-lg text-xs px-1'} ${status === v ? `${STATUS[v].cls} border shadow-sm` : 'text-ink-soft'}`}>
                          {label}
                        </button>
                      ))}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Chip({ children, tone, dot, c }) {
  return (
    <span className={`inline-flex items-center rounded-full font-semibold ${tone} ${c ? 'gap-1 px-1.5 py-0.5 text-[8.5px]' : 'gap-1.5 px-2.5 py-1 text-xs'}`}>
      <span className={`rounded-full ${dot} ${c ? 'w-1 h-1' : 'w-1.5 h-1.5'}`} />{children}
    </span>
  );
}

const QUICK_ALLERGENS = ['milk', 'eggs', 'wheat', 'peanuts', 'tree_nuts', 'soy'];

// Add an item from the phone: a name, an optional price, and the few
// things worth saying about it. Everything else is the owner's, in the
// dashboard.
function AddForm({ section, compact: c, onAdd, onCancel }) {
  const [name, setName] = useState('');
  const [price, setPrice] = useState('');
  const [allergens, setAllergens] = useState([]);
  const [soon, setSoon] = useState(false);
  const [featured, setFeatured] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const toggle = (a) => setAllergens((list) => (list.includes(a) ? list.filter((x) => x !== a) : [...list, a]));

  const submit = async (e) => {
    e.preventDefault();
    const amount = price.trim() === '' ? null : Number(price.replace(/[$,\s]/g, ''));
    if (amount !== null && (!Number.isFinite(amount) || amount < 0)) { setError('Prices are numbers, like 4.50.'); return; }
    setBusy(true);
    setError('');
    try {
      await onAdd({ name: name.trim(), price: amount, allergens, is_featured: featured, status: soon ? 'coming_soon' : 'available' });
    } catch (err) { setError(err.message || 'That didn’t save. Try again.'); setBusy(false); }
  };

  const chip = (on) => `rounded-full border font-semibold ${c ? 'px-1.5 h-5 text-[8.5px]' : 'px-3 h-8 text-xs'} ${on ? 'bg-ink text-white border-ink' : 'bg-white text-ink-soft border-line'}`;
  return (
    <form onSubmit={submit} aria-label={`Add to ${section.name}`}
      className={`bg-white border border-line shadow-sm ${c ? 'rounded-lg p-1.5 mb-1.5 space-y-1' : 'rounded-xl p-3 mb-2 space-y-2.5'}`}>
      <div className={`flex ${c ? 'gap-1' : 'gap-2'}`}>
        <input className={`field flex-1 min-w-0 ${c ? '!h-6 !px-1.5 !text-[10px] !rounded-md' : ''}`} placeholder="Name, like Peach Cobbler"
          value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required autoFocus={!c} aria-label="Name" />
        <input className={`field ${c ? '!w-12 !h-6 !px-1.5 !text-[10px] !rounded-md' : 'w-24'}`} placeholder="Price" inputMode="decimal"
          value={price} onChange={(e) => setPrice(e.target.value)} aria-label="Price (optional)" />
      </div>
      {!c && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Contains">
          {QUICK_ALLERGENS.map((a) => (
            <button key={a} type="button" onClick={() => toggle(a)} aria-pressed={allergens.includes(a)} className={chip(allergens.includes(a))}>
              {ALLERGENS[a]}
            </button>
          ))}
        </div>
      )}
      <div className={`flex flex-wrap items-center ${c ? 'gap-1' : 'gap-1.5'}`}>
        <button type="button" onClick={() => setFeatured((v) => !v)} aria-pressed={featured} className={chip(featured)}>★ Feature</button>
        <button type="button" onClick={() => setSoon((v) => !v)} aria-pressed={soon} className={chip(soon)}>Coming soon</button>
        <span className="flex-1" />
        {!c && <button type="button" className="text-sm text-muted underline" onClick={onCancel}>Cancel</button>}
        <button type="submit" disabled={busy || !name.trim()}
          className={`rounded-full font-bold bg-ink text-white disabled:opacity-40 ${c ? 'h-5 px-2.5 text-[9px]' : 'h-9 px-4 text-sm'}`}>
          {busy ? 'Adding…' : 'Add'}
        </button>
      </div>
      {error && <p role="alert" className={`text-red-700 ${c ? 'text-[9px]' : 'text-sm'}`}>{error}</p>}
    </form>
  );
}
