import { useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { FONTS, resolveTheme } from '../menu/theme';
import TvStage from '../menu/TvStage';
import WebMenu from '../menu/WebMenu';

// Brand & appearance: one look for the TVs, the website menu and the menu
// page. Changes show in the preview straight away and reach the screens
// only on Save.
const PRESETS = [
  { name: 'Parlor', theme: { primary: '#2C3D83', accent: '#F295BF', background: '#FBF7F0', text: '#3A3A48', heading_font: 'lora', body_font: 'nunito' } },
  { name: 'Espresso', theme: { primary: '#3B2A20', accent: '#C8813A', background: '#F6F1EA', text: '#2E2622', heading_font: 'playfair', body_font: 'inter' } },
  { name: 'Bakehouse', theme: { primary: '#7A3B2E', accent: '#E8B04B', background: '#FFF9F0', text: '#3D2B25', heading_font: 'merriweather', body_font: 'carlito' } },
  { name: 'Harbor', theme: { primary: '#1F5F6B', accent: '#F08A5D', background: '#F4F7F6', text: '#1D3B40', heading_font: 'gelasio', body_font: 'montserrat' } },
  { name: 'Chalkboard', theme: { primary: '#F4F1E8', accent: '#F2C14E', background: '#22262B', text: '#E8E4DA', heading_font: 'montserrat', body_font: 'nunito' } },
  { name: 'Plain', theme: { primary: '#1F2A44', accent: '#E4572E', background: '#FFFFFF', text: '#2A2A2A', heading_font: 'inter', body_font: 'inter' } },
];
const COLORS = [
  ['primary', 'Headings and prices'],
  ['accent', 'Accent: underlines, tags, featured'],
  ['background', 'Background'],
  ['text', 'Text'],
];
const PREVIEW_SCREEN = { orientation: 'landscape', rotate: 0, layout: 'columns', columns: 0, section_ids: null,
  show_descriptions: true, show_header: true, page_seconds: 3600 };

// WCAG contrast ratio, to warn before a shop saves a menu nobody can read.
function luminance(hex) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
}

export default function Look() {
  const qc = useQueryClient();
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  const pid = me?.store?.public_id;
  const { data: menu } = useQuery({ queryKey: ['public-menu', pid], queryFn: () => api.publicMenu(pid), enabled: !!pid });
  const saved = useMemo(() => (me ? { ...resolveTheme(me.store.theme), logo_upload_id: me.store.logo_upload_id, logo: me.store.logo } : null), [me]);
  const [draft, setDraft] = useState(null);
  const [view, setView] = useState('tv');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => { if (saved && !draft) setDraft(saved); }, [saved, draft]);
  if (!draft || !menu) return <p className="text-muted">Loading…</p>;

  const set = (k, v) => { setDraft((d) => ({ ...d, [k]: v })); setDone(false); };
  const changed = JSON.stringify(draft) !== JSON.stringify(saved);
  const previewMenu = { ...menu, store: { ...menu.store, theme: draft, logo: draft.logo } };
  const warnings = [];
  if (contrast(draft.text, draft.background) < 4.5) warnings.push('The text is hard to read on this background.');
  if (contrast(draft.primary, draft.background) < 3) warnings.push('Headings and prices are hard to see on this background.');

  const pickLogo = async (file) => {
    if (!file) return;
    setBusy(true);
    setError('');
    try {
      const up = await api.upload(file);
      setDraft((d) => ({ ...d, logo_upload_id: up.id, logo: up.url }));
      setDone(false);
    } catch (e) { setError(e.message); }
    setBusy(false);
  };

  const save = async () => {
    setBusy(true);
    setError('');
    try {
      const { logo, ...theme } = draft;
      await api.saveTheme(theme);
      await qc.invalidateQueries({ queryKey: ['me'] });
      qc.invalidateQueries({ queryKey: ['public-menu', pid] });
      setDraft(null);
      setDone(true);
    } catch (e) { setError(e.message); }
    setBusy(false);
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Look</h1>
        <p className="text-sm text-muted mt-1">Your colors, fonts and logo, for your in-store menus, your website menu and your menu page at once.</p>
      </div>

      <section>
        <div className="flex gap-1 mb-2">
          {[['tv', 'In store'], ['web', 'Website']].map(([k, label]) => (
            <button key={k} type="button" onClick={() => setView(k)} aria-pressed={view === k}
              className={`px-3 py-1.5 rounded-lg text-sm font-semibold ${view === k ? 'bg-ink text-white' : 'text-ink-soft border border-line'}`}>{label}</button>
          ))}
        </div>
        {view === 'tv' ? (
          <div className="rounded-xl overflow-hidden border border-line" style={{ aspectRatio: '16 / 9' }}>
            <TvStage payload={{ screen: PREVIEW_SCREEN, menu: previewMenu, slides: [] }} />
          </div>
        ) : (
          <div className="rounded-xl border border-line overflow-auto max-h-[480px] bg-white">
            <WebMenu menu={previewMenu} options={{ heading: true, maxColumns: 2 }} />
          </div>
        )}
      </section>

      <section className="bg-white border border-line rounded-card p-4">
        <h2 className="font-bold mb-2">Start from a look</h2>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          {PRESETS.map((p) => (
            <button key={p.name} type="button" onClick={() => { setDraft((d) => ({ ...d, ...p.theme })); setDone(false); }}
              className="rounded-xl border border-line p-3 text-left" style={{ background: p.theme.background }}>
              <div style={{ fontFamily: FONTS[p.theme.heading_font].stack, color: p.theme.primary, fontWeight: 700, fontSize: 18 }}>{p.name}</div>
              <div className="flex gap-1 mt-2">
                {['primary', 'accent', 'text'].map((k) => <span key={k} className="w-5 h-5 rounded-full border border-black/10" style={{ background: p.theme[k] }} />)}
              </div>
            </button>
          ))}
        </div>
      </section>

      <section className="bg-white border border-line rounded-card divide-y divide-line">
        <div className="px-4 py-3">
          <div className="font-semibold mb-2">Logo</div>
          <div className="flex items-center gap-3 flex-wrap">
            {draft.logo ? <img src={draft.logo} alt="" className="h-14 max-w-48 object-contain border border-line rounded-lg p-1" style={{ background: draft.background }} />
              : <span className="text-sm text-muted">No logo yet. The shop name shows instead.</span>}
            <label className="btn btn-ghost cursor-pointer">
              {draft.logo ? 'Replace' : 'Upload a logo'}
              <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => pickLogo(e.target.files?.[0])} />
            </label>
            {draft.logo && <button type="button" className="text-sm underline text-ink-soft" onClick={() => { set('logo_upload_id', null); set('logo', null); }}>Remove</button>}
          </div>
          <p className="text-xs text-muted mt-1.5">A PNG with a see-through background looks best on every color.</p>
        </div>
        {COLORS.map(([k, label]) => (
          <div key={k} className="flex items-center gap-3 px-4 py-3">
            <span className="flex-1 font-semibold">{label}</span>
            <input type="color" value={draft[k]} onChange={(e) => set(k, e.target.value.toUpperCase())} aria-label={label}
              className="w-12 h-10 rounded-lg border border-line bg-white p-1" />
            <input className="field w-28 font-mono text-sm" value={draft[k]} maxLength={7} aria-label={`${label} hex`}
              onChange={(e) => { const v = e.target.value; if (/^#[0-9A-Fa-f]{0,6}$/.test(v)) set(k, v.toUpperCase()); }}
              onBlur={() => { if (!/^#[0-9A-F]{6}$/.test(draft[k])) set(k, saved[k]); }} />
          </div>
        ))}
        {[['heading_font', 'Heading font'], ['body_font', 'Text font']].map(([k, label]) => (
          <div key={k} className="px-4 py-3">
            <div className="font-semibold mb-1.5">{label}</div>
            <select className="field" value={draft[k]} onChange={(e) => set(k, e.target.value)} style={{ fontFamily: FONTS[draft[k]].stack }}>
              {Object.entries(FONTS).map(([fk, f]) => <option key={fk} value={fk} style={{ fontFamily: f.stack }}>{f.label}</option>)}
            </select>
          </div>
        ))}
        <Slider label="Text size" value={draft.scale} min={70} max={140} step={5} show={(v) => `${v}%`} onChange={(v) => set('scale', v)}
          hint="On in-store screens, a menu too long for the screen still shrinks to fit." />
        <Slider label="Line spacing" value={draft.line_height} min={1.1} max={2} step={0.05} show={(v) => v.toFixed(2)} onChange={(v) => set('line_height', v)} />
      </section>

      {warnings.length > 0 && (
        <div className="rounded-card border border-warn/40 bg-warn/10 px-4 py-3 text-sm" role="status">
          {warnings.map((w) => <div key={w}>{w}</div>)}
        </div>
      )}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}

      <div className="sticky bottom-0 bg-paper/95 backdrop-blur border-t border-line -mx-4 px-4 py-3 flex gap-2 items-center">
        <span className="flex-1 text-sm text-muted">{done ? 'Saved. Your in-store menus and website update within a minute.' : changed ? 'Not saved yet.' : 'No changes.'}</span>
        <button type="button" className="btn btn-ghost" disabled={!changed || busy} onClick={() => setDraft(saved)}>Undo</button>
        <button type="button" className="btn btn-primary" disabled={!changed || busy} onClick={save}>Save</button>
      </div>
    </div>
  );
}

function Slider({ label, value, min, max, step, show, onChange, hint }) {
  return (
    <div className="px-4 py-3">
      <div className="flex justify-between font-semibold"><span>{label}</span><span className="text-ink-soft">{show(value)}</span></div>
      <input type="range" className="w-full mt-2 accent-[var(--color-ink)]" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))} aria-label={label} />
      {hint && <div className="text-xs text-muted mt-1">{hint}</div>}
    </div>
  );
}
