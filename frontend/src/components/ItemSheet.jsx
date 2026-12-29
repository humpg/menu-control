import { useEffect, useState } from 'react';
import { ALLERGENS, api } from '../lib/api';
import Sheet from './Sheet';
import Switch from './Switch';
import { ProNote, usePlan } from './Pro';
import { STATUS, statusOf } from './StaffScreen';

const SUGGESTED_TAGS = ['New', 'Vegan', 'GF', 'Seasonal', 'Spicy', 'House favorite'];

function blank(sectionId) {
  return { section_id: sectionId, name: '', description: '', prices: [{ label: '', amount: '' }],
    tags: [], allergens: [], is_featured: false, status: 'available', calories: '',
    photo_upload_id: null, photo: null, name_alt: '', description_alt: '' };
}

// Add or edit one item. `item` null means a new item in `sectionId`.
export default function ItemSheet({ open, item, sectionId, sections, onClose, onSave, onDelete, altLanguage = null, location = null, locationPrices = null }) {
  const [own, setOwn] = useState({ on: false, rows: [] });   // a price of the location's own
  const [f, setF] = useState(blank(sectionId));
  const [tagDraft, setTagDraft] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setF(item
      ? { ...item, status: statusOf(item), description: item.description || '', calories: item.calories || '',
          name_alt: item.name_alt || '', description_alt: item.description_alt || '',
          prices: item.prices.length ? item.prices.map((p) => ({ ...p, amount: p.amount.toFixed(2) })) : [{ label: '', amount: '' }] }
      : blank(sectionId));
    setTagDraft('');
    setError('');
    setBusy(false);
    setOwn(locationPrices?.length ? { on: true, rows: locationPrices.map((p) => ({ label: p.label, amount: p.amount.toFixed(2) })) }
      : { on: false, rows: (item?.prices?.length ? item.prices : [{ label: '', amount: '' }]).map((p) => ({ label: p.label, amount: String(p.amount ?? '') })) });
  }, [open, item, sectionId, locationPrices]);

  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const setPrice = (i, k, v) => set('prices', f.prices.map((p, j) => (j === i ? { ...p, [k]: v } : p)));
  const addTag = (t) => {
    const tag = t.trim();
    if (tag && !f.tags.some((x) => x.toLowerCase() === tag.toLowerCase()) && f.tags.length < 8) set('tags', [...f.tags, tag]);
    setTagDraft('');
  };
  const fromSq = item?.square_allergens || [];
  const toggleAllergen = (a) =>set('allergens', f.allergens.includes(a) ? f.allergens.filter((x) => x !== a) : [...f.allergens, a]);

  const ownPrices = () => own.rows
    .filter((p) => String(p.amount).trim() !== '')
    .map((p) => ({ label: p.label.trim(), amount: Number(String(p.amount).replace(/[$,\s]/g, '')) }))
    .filter((p) => Number.isFinite(p.amount) && p.amount >= 0);

  const save = async (e) => {
    e?.preventDefault();
    const prices = [];
    for (const p of f.prices) {
      if (String(p.amount).trim() === '' && !p.label.trim()) continue;
      const amount = Number(String(p.amount).replace(/[$,\s]/g, ''));
      if (!Number.isFinite(amount) || amount < 0) { setError('Prices must be numbers, like 4.50.'); return; }
      prices.push({ label: p.label.trim(), amount });
    }
    const pendingTag = tagDraft.trim();
    const tags = pendingTag && !f.tags.includes(pendingTag) ? [...f.tags, pendingTag] : f.tags;
    setBusy(true);
    setError('');
    try {
      await onSave({ section_id: f.section_id, name: f.name, description: f.description.trim() || null, prices,
        tags, allergens: f.allergens, is_featured: f.is_featured, status: f.status, calories: f.calories.trim() || null,
        photo_upload_id: f.photo_upload_id || null,
        ...(location ? { location_prices: own.on ? ownPrices() : null } : {}),
        ...(altLanguage ? { name_alt: f.name_alt.trim() || null, description_alt: f.description_alt.trim() || null } : {}) });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Sheet open={open} onClose={onClose} title={item ? 'Edit item' : 'New item'}
      footer={<>
        {item && !item.square_item_id && <button type="button" className="btn btn-danger" onClick={() => onDelete(item)} disabled={busy}>Delete</button>}
        <span className="flex-1" />
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button type="submit" form="item-form" className="btn btn-primary" disabled={busy || !f.name.trim()}>Save</button>
      </>}>
      <form id="item-form" onSubmit={save} className="space-y-4">
        <PhotoField photo={f.photo} onChange={(up) => setF((x) => ({ ...x, photo_upload_id: up?.id || null, photo: up?.url || null }))} />
        {item?.square_item_id ? (
          <div className="rounded-xl border border-line bg-paper px-4 py-3 space-y-1">
            <div className="text-xs font-bold uppercase tracking-widest text-muted">From Square</div>
            <div className="font-semibold">{item.name}</div>
            {item.description && <div className="text-sm text-ink-soft">{item.description}</div>}
            <div className="text-sm">{item.prices.map((pr) => `${pr.label ? `${pr.label} ` : ''}$${pr.amount.toFixed(2)}`).join(' · ') || 'No price'}</div>
            <p className="text-xs text-muted pt-1">The name, description and prices come from Square. Change them in Square and they update here within a few minutes.</p>
          </div>
        ) : (
          <>
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Name</span>
            <input className="field" value={f.name} onChange={(e) => set('name', e.target.value)} maxLength={80} required autoFocus={!item} />
          </label>
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Description <span className="font-normal text-muted">(optional)</span></span>
            <textarea className="field" rows={2} value={f.description} onChange={(e) => set('description', e.target.value)} maxLength={300} />
          </label>

          <div>
            <span className="block text-sm font-semibold mb-1">Price</span>
            <div className="space-y-2">
              {f.prices.map((p, i) => (
                <div key={i} className="flex gap-2 items-center">
                  <input className="field flex-1" placeholder={f.prices.length > 1 ? 'Size, e.g. Small' : 'Label (optional)'} value={p.label}
                    onChange={(e) => setPrice(i, 'label', e.target.value)} maxLength={20} aria-label={`Size ${i + 1} label`} />
                  <div className="relative w-28">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted">$</span>
                    <input className="field pl-6" inputMode="decimal" placeholder="0.00" value={p.amount}
                      onChange={(e) => setPrice(i, 'amount', e.target.value)} aria-label={`Size ${i + 1} price`} />
                  </div>
                  {f.prices.length > 1 && (
                    <button type="button" className="text-muted text-xl px-1" aria-label="Remove this size"
                      onClick={() => set('prices', f.prices.filter((_, j) => j !== i))}>×</button>
                  )}
                </div>
              ))}
            </div>
            {f.prices.length < 6 && (
              <button type="button" className="text-sm font-semibold underline mt-2"
                onClick={() => set('prices', [...f.prices, { label: '', amount: '' }])}>+ Add a size</button>
            )}
            <p className="text-xs text-muted mt-1">Leave the price empty for items without one, like a flavor list.</p>
          </div>

          </>
        )}

        <div>
          <span className="block text-sm font-semibold mb-1">Tags</span>
          <div className="flex flex-wrap gap-2">
            {f.tags.map((t) => (
              <button type="button" key={t} onClick={() => set('tags', f.tags.filter((x) => x !== t))}
                className="px-3 py-1 rounded-full bg-ink text-white text-sm" aria-label={`Remove tag ${t}`}>{t} ×</button>
            ))}
            {SUGGESTED_TAGS.filter((t) => !f.tags.includes(t)).map((t) => (
              <button type="button" key={t} onClick={() => addTag(t)}
                className="px-3 py-1 rounded-full border border-line text-sm text-ink-soft">+ {t}</button>
            ))}
          </div>
          <input className="field mt-2" placeholder="Your own tag, then Enter" value={tagDraft} maxLength={20}
            onChange={(e) => setTagDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addTag(tagDraft); } }} />
        </div>

        <div>
          <span className="block text-sm font-semibold mb-1">Contains</span>
          <div className="flex flex-wrap gap-2">
            {Object.entries(ALLERGENS).map(([k, label]) => {
              // Square's ingredients: shown ticked, and changed in Square.
              const fromSquare = fromSq.includes(k);
              const on = fromSquare || f.allergens.includes(k);
              return (
                <button type="button" key={k} onClick={() => toggleAllergen(k)} aria-pressed={on} disabled={fromSquare}
                  title={fromSquare ? 'From Square. Change it in Square.' : undefined}
                  className={`px-3 py-1 rounded-full text-sm border ${on ? 'bg-warn text-white border-warn' : 'border-line text-ink-soft'} ${fromSquare ? 'opacity-80 cursor-not-allowed' : ''}`}>
                  {fromSquare && <span aria-hidden>■ </span>}{label}
                </button>
              );
            })}
          </div>
          {fromSq.length > 0 && (
            <p className="text-xs text-muted mt-2">
              ■ From the item’s ingredients in Square. Change those in Square; tick anything else here.
              {fromSq.includes('gluten') && ' Square has one “Gluten”, so Menu Control marks Wheat too, to be safe.'}
            </p>
          )}
        </div>

        {altLanguage && (
          <div className="rounded-xl border border-line p-3 space-y-2">
            <div className="text-sm font-semibold">In {altLanguage}</div>
            <input className="field" placeholder="Name" value={f.name_alt} maxLength={80} onChange={(e) => set('name_alt', e.target.value)} aria-label={`Name in ${altLanguage}`} />
            <textarea className="field" rows={2} placeholder="Description (optional)" value={f.description_alt} maxLength={300}
              onChange={(e) => set('description_alt', e.target.value)} aria-label={`Description in ${altLanguage}`} />
          </div>
        )}

        <label className="block">
          <span className="block text-sm font-semibold mb-1">Calories <span className="font-normal text-muted">(optional)</span></span>
          <input className="field max-w-48" placeholder="250, or 250–480" value={f.calories} maxLength={20}
            onChange={(e) => set('calories', e.target.value)} />
          <span className="block text-xs text-muted mt-1">Shown as “250 cal”. Turn calories off for the whole menu in Account → Shop settings.</span>
        </label>

        {location && (
          <div className="rounded-xl border border-line p-3 space-y-2">
            <label className="flex items-center gap-2 text-sm font-semibold">
              <input type="checkbox" checked={own.on} onChange={(e) => setOwn((o) => ({ ...o, on: e.target.checked }))} />
              A different price at {location}
            </label>
            {own.on && own.rows.map((p, i) => (
              <div key={i} className="flex gap-2">
                <input className="field flex-1" placeholder="Size (optional)" value={p.label} maxLength={20}
                  onChange={(e) => setOwn((o) => ({ ...o, rows: o.rows.map((r, j) => (j === i ? { ...r, label: e.target.value } : r)) }))} />
                <input className="field w-28" placeholder="0.00" inputMode="decimal" value={p.amount}
                  onChange={(e) => setOwn((o) => ({ ...o, rows: o.rows.map((r, j) => (j === i ? { ...r, amount: e.target.value } : r)) }))} />
              </div>
            ))}
          </div>
        )}

        <fieldset>
          <legend className="block text-sm font-semibold mb-1">{location ? `Right now at ${location}` : 'Right now it’s'}</legend>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
            {Object.entries(STATUS).map(([v, st]) => (
              <button key={v} type="button" onClick={() => set('status', v)} aria-pressed={f.status === v}
                className={`h-11 rounded-xl border text-sm font-bold ${f.status === v ? st.cls : 'bg-white text-ink border-line'}`}>
                {st.label}
              </button>
            ))}
          </div>
          <p className="text-xs text-muted mt-1.5">{STATUS_HINTS[f.status]}</p>
          {item?.square_sold_out && f.status === 'available' && (
            <p className="text-xs text-warn mt-1">Square has this marked sold out, so customers see it sold out until it’s back on in Square.</p>
          )}
        </fieldset>

        <div className="border border-line rounded-xl">
          <Row label="Featured" hint="Highlighted on your in-store menus and website.">
            <Switch checked={f.is_featured} onChange={(v) => set('is_featured', v)} label="Featured" />
          </Row>
        </div>

        {sections.length > 1 && (
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Section</span>
            <select className="field" value={f.section_id} onChange={(e) => set('section_id', Number(e.target.value))}>
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </form>
    </Sheet>
  );
}

const STATUS_HINTS = {
  available: 'On your in-store menus and website as usual.',
  sold_out: 'Crossed out or taken off your in-store menus and website, as you choose in settings.',
  coming_soon: 'On your menus with a “Coming soon” mark, for something that’s on its way.',
  hidden: 'Kept here, but not shown to customers. Your team can still turn it back on from their phones.',
};

function Row({ label, hint, children }) {
  return (
    <div className="flex items-center gap-3 px-3 py-3">
      <div className="flex-1">
        <div className="font-semibold">{label}</div>
        <div className="text-xs text-muted">{hint}</div>
      </div>
      {children}
    </div>
  );
}

// A photo for the item: shown on featured cards, and in the rows where the
// website or a screen is set to show photos.
function PhotoField({ photo, onChange }) {
  const { pro } = usePlan();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const pick = async (file) => {
    if (!file) return;
    setBusy(true);
    setError('');
    try { onChange(await api.upload(file)); } catch (e) { setError(e.message); }
    setBusy(false);
  };
  return (
    <div className="flex items-center gap-3">
      {photo ? <img src={photo} alt="" className="w-20 h-20 rounded-xl object-cover border border-line" />
        : <div className="w-20 h-20 rounded-xl border border-dashed border-line flex items-center justify-center text-xs text-muted text-center">No photo</div>}
      <div className="space-y-1">
        {pro ? (
          <label className="btn btn-ghost cursor-pointer text-sm">
            {busy ? 'Uploading…' : photo ? 'Change photo' : 'Add a photo'}
            <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" className="sr-only" disabled={busy} onChange={(e) => pick(e.target.files?.[0])} />
          </label>
        ) : <ProNote>{photo ? 'Changing the photo' : 'An item photo'}</ProNote>}
        {photo && <button type="button" className="block text-sm text-ink-soft underline" onClick={() => onChange(null)}>Remove</button>}
        {error && <p role="alert" className="text-xs text-red-700">{error}</p>}
      </div>
    </div>
  );
}
