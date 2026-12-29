import { useEffect, useMemo, useState } from 'react';
import Sheet from './Sheet';
import Switch from './Switch';
import {
  CONNECTIONS, DEFAULT_DISTANCE, DISTANCES, KINDS, MONITORS, PLATFORMS, PROJECTORS, SHAPES, STICKS, TVS,
  computeProfile, platformFor, shapeName, warningsFor,
} from '../lib/displays';

// "Tell us about this display": what it is, what make and model, how big,
// how it's hung and how far away people stand. Each answer is optional
// past the first, with "Not listed" and exact measurements as the way out,
// so nobody is forced into a guess that draws the menu wrong.
const CM = 2.54;
const BRANDS = [...new Set(TVS.map((t) => t.brand))];
const CONNECTIONS_FOR = { tv: ['built_in', 'stick', 'computer'], monitor: ['computer', 'stick'], projector: ['computer', 'stick', 'built_in'] };
const PROJECTOR_SIZES = [80, 100, 120, 150];

function fromSaved(saved, kind) {
  if (saved) {
    const tv = TVS.find((t) => t.id === saved.catalog_id);
    const mon = MONITORS.find((m) => m.id === saved.catalog_id);
    const pro = PROJECTORS.find((p) => p.id === saved.catalog_id);
    const listedSize = (tv && tv.sizes.includes(saved.diagonal_in)) || mon
      || (pro && PROJECTOR_SIZES.includes(saved.diagonal_in) && !saved.width_in);
    return {
      ...saved, brand: saved.brand || '', model: saved.model || '',
      tvBrand: tv ? tv.brand : (saved.kind === 'tv' && saved.brand ? '__other' : ''),
      custom: !listedSize, sizeMode: saved.width_in ? 'wh' : 'diag', shape: saved.shape || '16:9',
    };
  }
  return { kind, connection: null, stick: null, catalog_id: null, brand: '', model: '', tvBrand: '',
    diagonal_in: null, width_in: null, height_in: null, res_width: null, res_height: null,
    shape: '16:9', unit: 'in', sizeMode: 'diag', custom: false, mount: 'landscape',
    viewing_ft: DEFAULT_DISTANCE[kind] || 8, safe_margin: 0, high_contrast: kind === 'projector' };
}

export default function DisplaySetup({ open, saved, reported, onClose, onSave, onTest, testing }) {
  const [d, setD] = useState(() => fromSaved(saved, 'tv'));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) { setD(fromSaved(saved, saved?.kind || 'tv')); setError(''); setBusy(false); } }, [open, saved]);
  const set = (patch) => setD((x) => ({ ...x, ...patch }));

  const chooseKind = (kind) => setD({ ...fromSaved(null, kind), mount: d.mount });
  const tv = TVS.find((t) => t.id === d.catalog_id);
  const profile = useMemo(() => computeProfile(d), [d]);
  const warnings = useMemo(() => warningsFor(d, profile, reported), [d, profile, reported]);
  const platform = PLATFORMS[platformFor(d)];
  const sizeKnown = !!(d.diagonal_in || (d.width_in && d.height_in));
  const ready = d.kind && d.connection && (d.connection !== 'stick' || d.stick);

  // Sizes are kept in inches; centimetres are converted as they're typed.
  const toIn = (v) => (v === '' || v == null ? null : Number(v) / (d.unit === 'cm' ? CM : 1));
  const shown = (v) => (v == null ? '' : String(Math.round((d.unit === 'cm' ? v * CM : v) * 10) / 10));

  const save = async () => {
    setBusy(true);
    setError('');
    const { tvBrand, custom, sizeMode, clamped, long_side_in, ...rest } = { ...d, ...profile };
    const body = {
      ...rest,
      platform: platformFor(d),
      brand: d.brand || (tv ? tv.brand : null) || null,
      model: d.model || (tv ? tv.series : null) || MONITORS.find((m) => m.id === d.catalog_id)?.label
        || PROJECTORS.find((p) => p.id === d.catalog_id)?.label || null,
      width_in: sizeMode === 'wh' ? d.width_in : null,
      height_in: sizeMode === 'wh' ? d.height_in : null,
    };
    try { await onSave(body); } catch (e) { setError(e.message); setBusy(false); }
  };

  return (
    <Sheet open={open} onClose={onClose} title="This display"
      footer={<>
        <span className="flex-1" />
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button type="button" className="btn btn-primary" disabled={!ready || busy} onClick={save}>Save</button>
      </>}>
      <Step n={1} title="What is it?">
        <div className="grid grid-cols-3 gap-2">
          {KINDS.map((k) => (
            <Choice key={k.key} on={d.kind === k.key} onClick={() => chooseKind(k.key)} title={k.label} blurb={k.blurb} />
          ))}
        </div>
      </Step>

      <Step n={2} title="What shows the web page?">
        <div className="grid sm:grid-cols-3 gap-2">
          {CONNECTIONS_FOR[d.kind].map((c) => (
            <Choice key={c} on={d.connection === c} onClick={() => set({ connection: c, stick: null })}
              title={CONNECTIONS[c].label} blurb={CONNECTIONS[c].blurb} />
          ))}
        </div>
        {d.connection === 'stick' && (
          <select className="field mt-2" value={d.stick || ''} onChange={(e) => set({ stick: e.target.value || null })} aria-label="Which stick or box">
            <option value="">Which one?</option>
            {STICKS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
        )}
      </Step>

      <Step n={3} title={d.kind === 'projector' ? 'Which projector?' : 'Make and model'}>
        {d.kind === 'tv' && (
          <div className="space-y-2">
            <select className="field" value={d.tvBrand} aria-label="Brand"
              onChange={(e) => set({ tvBrand: e.target.value, catalog_id: null, diagonal_in: null, custom: e.target.value === '__other', brand: '', model: '' })}>
              <option value="">Brand</option>
              {BRANDS.map((b) => <option key={b} value={b}>{b}</option>)}
              <option value="__other">Not listed</option>
            </select>
            {d.tvBrand && d.tvBrand !== '__other' && (
              <select className="field" value={d.catalog_id || ''} aria-label="Series"
                onChange={(e) => set({ catalog_id: e.target.value || null, diagonal_in: null, custom: false })}>
                <option value="">Which kind?</option>
                {TVS.filter((t) => t.brand === d.tvBrand).map((t) => <option key={t.id} value={t.id}>{t.series}</option>)}
              </select>
            )}
            {d.tvBrand === '__other' && (
              <div className="grid grid-cols-2 gap-2">
                <input className="field" placeholder="Brand" value={d.brand} maxLength={60} onChange={(e) => set({ brand: e.target.value })} />
                <input className="field" placeholder="Model (optional)" value={d.model} maxLength={80} onChange={(e) => set({ model: e.target.value })} />
              </div>
            )}
            {tv && (
              <Chips label="Size" items={[...tv.sizes.map((s) => [s, `${s}"`]), ['other', 'Other']]}
                value={d.custom ? 'other' : d.diagonal_in}
                onPick={(v) => (v === 'other' ? set({ custom: true }) : set({ custom: false, diagonal_in: v, width_in: null, height_in: null, sizeMode: 'diag', res_width: tv.res[0], res_height: tv.res[1] }))} />
            )}
            {tv?.note && <p className="text-xs text-muted">{tv.note}</p>}
          </div>
        )}
        {d.kind === 'monitor' && (
          <div className="grid sm:grid-cols-2 gap-1.5">
            {MONITORS.map((m) => (
              <Radio key={m.id} on={d.catalog_id === m.id && !d.custom} label={m.label}
                onClick={() => set({ catalog_id: m.id, custom: false, diagonal_in: m.diagonal, res_width: m.res[0], res_height: m.res[1], width_in: null, height_in: null, sizeMode: 'diag' })} />
            ))}
            <Radio on={d.custom} label="Another size" onClick={() => set({ custom: true, catalog_id: null })} />
          </div>
        )}
        {d.kind === 'projector' && (
          <div className="space-y-2">
            <select className="field" value={d.catalog_id || ''} aria-label="Projector resolution"
              onChange={(e) => { const p = PROJECTORS.find((x) => x.id === e.target.value); set({ catalog_id: p?.id || null, res_width: p?.res[0] || null, res_height: p?.res[1] || null }); }}>
              <option value="">Its resolution (on the label or in the manual)</option>
              {PROJECTORS.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
            <div className="grid grid-cols-2 gap-2">
              <input className="field" placeholder="Brand (optional)" value={d.brand} maxLength={60} onChange={(e) => set({ brand: e.target.value })} />
              <input className="field" placeholder="Model (optional)" value={d.model} maxLength={80} onChange={(e) => set({ model: e.target.value })} />
            </div>
            <Chips label="Picture size on the wall, corner to corner" items={[...PROJECTOR_SIZES.map((s) => [s, `${s}"`]), ['other', 'Measure it']]}
              value={d.custom ? 'other' : d.diagonal_in}
              onPick={(v) => (v === 'other' ? set({ custom: true }) : set({ custom: false, diagonal_in: v, width_in: null, height_in: null, sizeMode: 'diag' }))} />
          </div>
        )}
      </Step>

      {d.custom && (
        <Step n="3b" title="Exact size of the picture">
          <div className="flex flex-wrap gap-2 items-center">
            <Seg value={d.sizeMode} onChange={(v) => set({ sizeMode: v })} options={[['diag', 'Corner to corner'], ['wh', 'Width and height']]} />
            <Seg value={d.unit} onChange={(v) => set({ unit: v })} options={[['in', 'in'], ['cm', 'cm']]} />
          </div>
          {d.sizeMode === 'diag' ? (
            <div className="grid grid-cols-2 gap-2 mt-2">
              <Num label={`Diagonal (${d.unit})`} value={shown(d.diagonal_in)} onChange={(v) => set({ diagonal_in: toIn(v) })} />
              <label><span className="block text-xs font-semibold mb-1">Shape</span>
                <select className="field" value={d.shape} onChange={(e) => set({ shape: e.target.value })}>
                  {SHAPES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
              </label>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2 mt-2">
              <Num label={`Width (${d.unit})`} value={shown(d.width_in)} onChange={(v) => set({ width_in: toIn(v) })} />
              <Num label={`Height (${d.unit})`} value={shown(d.height_in)} onChange={(v) => set({ height_in: toIn(v) })} />
            </div>
          )}
          <p className="text-xs text-muted mt-1.5">Measure the lit picture, not the frame around it.</p>
          <details className="mt-2">
            <summary className="text-sm font-semibold cursor-pointer">Resolution, if you know it</summary>
            <div className="grid grid-cols-2 gap-2 mt-2">
              <Num label="Pixels across" value={d.res_width ?? ''} onChange={(v) => set({ res_width: v ? Math.round(Number(v)) : null })} />
              <Num label="Pixels down" value={d.res_height ?? ''} onChange={(v) => set({ res_height: v ? Math.round(Number(v)) : null })} />
            </div>
            <p className="text-xs text-muted mt-1">Sets the picture shape exactly. Leave empty to use the shape or measurements above.</p>
          </details>
        </Step>
      )}

      <Step n={4} title="How is it hung?">
        <Seg value={d.mount} onChange={(v) => set({ mount: v })} options={[['landscape', 'Wide (landscape)'], ['portrait', 'Tall (portrait)']]} />
      </Step>

      <Step n={5} title="How far away are the people reading it?">
        <div className="grid grid-cols-2 gap-2">
          {DISTANCES.map((x) => (
            <Choice key={x.ft} on={d.viewing_ft === x.ft} onClick={() => set({ viewing_ft: x.ft })} title={x.label} blurb={x.hint} />
          ))}
        </div>
        <div className="max-w-40 mt-2">
          <Num label="Or exactly (feet)" value={d.viewing_ft} onChange={(v) => v && set({ viewing_ft: Math.max(1, Math.min(150, Number(v))) })} />
        </div>
      </Step>

      <Step n={6} title="Edges and contrast">
        <div className="flex justify-between text-sm font-semibold"><span>Keep clear of the edges</span><span>{Math.round(d.safe_margin * 1000) / 10}%</span></div>
        <input type="range" className="w-full" min={0} max={0.06} step={0.005} value={d.safe_margin}
          onChange={(e) => set({ safe_margin: Number(e.target.value) })} aria-label="Edge margin" />
        <p className="text-xs text-muted">Some TVs crop the edge of the picture. Show the test card: if any of its edge lines are missing on the TV, move this up until they all show.</p>
        <button type="button" className="btn btn-ghost mt-2" onClick={onTest}>{testing ? 'Test card is showing — stop it' : 'Show the test card on the screen'}</button>
        <div className="flex items-center justify-between mt-3">
          <div>
            <div className="text-sm font-semibold">Contrast boost</div>
            <div className="text-xs text-muted">Stronger text and lines, for projectors and bright rooms.</div>
          </div>
          <Switch checked={d.high_contrast} onChange={(v) => set({ high_contrast: v })} label="Contrast boost" />
        </div>
      </Step>

      <div className="rounded-xl bg-paper border border-line px-4 py-3 text-sm space-y-1">
        <div className="font-semibold">What the screen will do</div>
        <div>Draw a {profile.aspect < 1 ? 'tall' : 'wide'} {shapeName(profile.aspect)} picture
          {profile.long_side_in ? `, about ${Math.round(profile.long_side_in)}" across the long side` : ''}.</div>
        <div>{sizeKnown
          ? <>Text at {Math.round(profile.text_scale * 100)}% for reading from {d.viewing_ft} ft.</>
          : <>Text at the standard size (add the size to tune it for {d.viewing_ft} ft).</>}</div>
        {d.safe_margin > 0 && <div>Leave {Math.round(d.safe_margin * 1000) / 10}% clear at every edge.</div>}
        {d.high_contrast && <div>Boost contrast.</div>}
      </div>

      {warnings.map((w) => (
        <div key={w.text} role="status"
          className={`rounded-xl px-4 py-3 text-sm border ${w.level === 'stop' ? 'border-red-300 bg-red-50 text-red-900' : w.level === 'warn' ? 'border-warn/40 bg-warn/10' : 'border-line bg-white'}`}>
          {w.level === 'stop' && <strong className="block">This setup can’t show the menu yet.</strong>}
          {w.text}
        </div>
      ))}
      {platform && platform.browser !== 'none' && (
        <div className="rounded-xl border border-line px-4 py-3 text-sm">
          <div className="font-semibold">Opening the menu on it</div>
          <p className="mt-1">{platform.how}</p>
          <p className="mt-1">The address is <strong>{window.location.host}/tv</strong>. Turn off the {d.kind === 'projector' ? 'projector’s' : 'display’s'} sleep or eco timer so it stays on.</p>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </Sheet>
  );
}

function Step({ n, title, children }) {
  return (
    <section>
      <h3 className="font-semibold mb-2"><span className="text-muted mr-1.5">{n}.</span>{title}</h3>
      {children}
    </section>
  );
}

function Choice({ on, onClick, title, blurb }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
      className={`text-left rounded-xl border p-3 ${on ? 'border-ink ring-2 ring-ink/15 bg-white' : 'border-line bg-white/60'}`}>
      <span className="block font-semibold text-sm">{title}</span>
      {blurb && <span className="block text-xs text-muted mt-0.5">{blurb}</span>}
    </button>
  );
}

function Radio({ on, label, onClick }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on}
      className={`text-left rounded-lg border px-3 py-2 text-sm ${on ? 'border-ink bg-white font-semibold' : 'border-line bg-white/60'}`}>{label}</button>
  );
}

function Chips({ label, items, value, onPick }) {
  return (
    <div>
      <div className="text-xs font-semibold mb-1">{label}</div>
      <div className="flex flex-wrap gap-1.5">
        {items.map(([v, text]) => (
          <button key={v} type="button" onClick={() => onPick(v)} aria-pressed={value === v}
            className={`px-3 py-1.5 rounded-lg text-sm font-semibold border ${value === v ? 'bg-ink text-white border-ink' : 'border-line text-ink-soft bg-white'}`}>{text}</button>
        ))}
      </div>
    </div>
  );
}

function Seg({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-[10px] border border-line overflow-hidden">
      {options.map(([v, label]) => (
        <button type="button" key={v} onClick={() => onChange(v)} aria-pressed={value === v}
          className={`px-3 min-h-[40px] text-sm font-semibold ${value === v ? 'bg-ink text-white' : 'bg-white text-ink-soft'}`}>{label}</button>
      ))}
    </div>
  );
}

// Keeps what's typed ("5.", "") as typed, and only follows `value` when it
// changes from outside (switching inches and centimetres, say).
function Num({ label, value, onChange }) {
  const [text, setText] = useState(String(value ?? ''));
  useEffect(() => {
    if (Number(text) !== Number(value ?? '') || (value === '' && text !== '')) setText(String(value ?? ''));
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <label>
      <span className="block text-xs font-semibold mb-1">{label}</span>
      <input className="field" inputMode="decimal" value={text} onChange={(e) => {
        const v = e.target.value.replace(/[^0-9.]/g, '');
        setText(v);
        onChange(v);
      }} />
    </label>
  );
}
