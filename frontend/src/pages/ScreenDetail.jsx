import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import TvStage from '../menu/TvStage';
import Sheet from '../components/Sheet';
import Switch from '../components/Switch';
import DisplaySetup from '../components/DisplaySetup';
import { KINDS, PLATFORMS, computeProfile, shapeName, warningsFor } from '../lib/displays';
import { StatusDot, seenText } from './Screens';
import { ProChip, ProNote, usePlan } from '../components/Pro';

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

// One TV: a live preview of exactly what it's being sent, its settings,
// and its slides. Settings save as they change.
export default function ScreenDetail() {
  const { pro } = usePlan();
  const { id } = useParams();
  const sid = Number(id);
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: screens = [] } = useQuery({ queryKey: ['screens'], queryFn: api.screens, refetchInterval: 20_000 });
  const { data: menu } = useQuery({ queryKey: ['menu'], queryFn: api.menu });
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.locations });
  const { data: preview } = useQuery({ queryKey: ['preview', sid], queryFn: () => api.screenPreview(sid), refetchInterval: 5_000 });
  const { data: slides = [] } = useQuery({ queryKey: ['slides', sid], queryFn: () => api.slides(sid) });
  // One shop on its own device has no address a customer's phone can reach,
  // so there is no QR code to offer (app/playback.py sends none either).
  const { data: site } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo, staleTime: 5 * 60_000 });
  const [slideSheet, setSlideSheet] = useState(null);
  const [displayOpen, setDisplayOpen] = useState(false);
  const screen = screens.find((s) => s.id === sid);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['screens'] });
    qc.invalidateQueries({ queryKey: ['preview', sid] });
    qc.invalidateQueries({ queryKey: ['slides', sid] });
  };
  const save = async (fields) => {
    qc.setQueryData(['screens'], (list) => list?.map((s) => (s.id === sid ? { ...s, ...fields } : s)));
    try { await api.updateScreen(sid, fields); } finally { refresh(); }
  };

  if (!screen || !menu) return <p className="text-muted">Loading…</p>;

  // The preview takes the display's real shape: as set up, else as the TV
  // reports it, else wide or tall.
  const rep = screen.reported;
  const previewAspect = screen.display?.aspect
    || (rep ? rep.width / rep.height : null)
    || (preview && (preview.screen.orientation === 'portrait' || [90, 270].includes(preview.screen.rotate)) ? 9 / 16 : 16 / 9);
  const testing = !!screen.testing_until;
  const toggleTest = async () => {
    if (testing) await api.stopScreenTest(sid); else await api.startScreenTest(sid);
    refresh();
  };
  const saveDisplay = async (body) => {
    await api.setScreenDisplay(sid, body);
    setDisplayOpen(false);
    refresh();
  };
  const chosen = screen.section_ids;

  const remove = async () => {
    if (!window.confirm(`Remove “${screen.name}”? The screen goes back to showing a pairing code.`)) return;
    await api.deleteScreen(sid);
    qc.invalidateQueries({ queryKey: ['screens'] });
    nav('/app/screens');
  };
  const newLink = async () => {
    if (!window.confirm('Disconnect whatever is showing this screen now? It goes back to a pairing code, and you pair it (or another screen) again.')) return;
    await api.newScreenLink(sid);
    refresh();
  };

  return (
    <div className="space-y-5">
      <div>
        <Link to="/app/screens" className="text-sm text-ink-soft underline">← All screens</Link>
        <div className="flex items-center gap-2 mt-2">
          <StatusDot online={screen.online} />
          <h1 className="text-2xl font-bold truncate">{screen.name}</h1>
        </div>
        <p className="text-sm text-muted">{seenText(screen)}</p>
      </div>

      <section>
        <div className="text-xs uppercase tracking-widest font-bold text-muted mb-2">What this screen shows now</div>
        <div className="mx-auto rounded-xl overflow-hidden border border-line bg-black shadow-sm"
          style={{ aspectRatio: String(previewAspect), maxWidth: previewAspect >= 1 ? '100%' : 300 }}>
          {preview ? <TvStage payload={preview} /> : null}
        </div>
      </section>

      <DisplayCard screen={screen} onSetUp={() => setDisplayOpen(true)} testing={testing} onTest={toggleTest} />

      <section className="bg-white border border-line rounded-card divide-y divide-line">
        <Field label="Name">
          <NameInput value={screen.name} onSave={(name) => save({ name })} />
        </Field>
        <Field label={screen.display ? 'Rotate' : 'Shape'} hint={screen.display
          ? 'For a display hung on its side whose own settings can’t turn the picture.'
          : 'Auto follows the screen. Set up the display above for more control. Rotate is for a screen hung on its side whose own settings can’t turn the picture.'}>
          <div className="flex flex-wrap gap-2">
            {!screen.display && (
              <Seg value={screen.orientation} onChange={(v) => save({ orientation: v })}
                options={[['auto', 'Auto'], ['landscape', 'Wide'], ['portrait', 'Tall']]} />
            )}
            <select className="field w-auto" value={screen.rotate} onChange={(e) => save({ rotate: Number(e.target.value) })} aria-label="Rotate">
              <option value={0}>No rotation</option>
              <option value={90}>Rotate 90°</option>
              <option value={270}>Rotate 270°</option>
              <option value={180}>Upside down</option>
            </select>
          </div>
        </Field>
        <Field label="Layout">
          <div className="flex flex-wrap gap-2">
            <Seg value={screen.layout} onChange={(v) => save({ layout: v })}
              options={[['columns', 'Columns'], ['featured', 'Featured on top']]} />
            <select className="field w-auto" value={screen.columns} onChange={(e) => save({ columns: Number(e.target.value) })} aria-label="Columns">
              <option value={0}>Columns: auto</option>
              {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n} column{n > 1 ? 's' : ''}</option>)}
            </select>
          </div>
        </Field>
        <Field label="Sections on this screen" hint="Handy with two screens: drinks on one, food on the other.">
          <div className="space-y-1.5">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={chosen === null} onChange={(e) => save(e.target.checked ? { show_all_sections: true } : { section_ids: menu.sections.map((s) => s.id) })} />
              <span>All sections, including new ones</span>
            </label>
            {chosen !== null && menu.sections.map((s) => (
              <label key={s.id} className="flex items-center gap-2 pl-6">
                <input type="checkbox" checked={chosen.includes(s.id)}
                  onChange={(e) => save({ section_ids: e.target.checked ? [...chosen, s.id] : chosen.filter((x) => x !== s.id) })} />
                <span>{s.name}{s.is_hidden && <span className="text-muted text-sm"> (hidden)</span>}</span>
              </label>
            ))}
          </div>
        </Field>
        <Toggle label="Shop name at the top" checked={screen.show_header} onChange={(v) => save({ show_header: v })} />
        <Toggle label="Item descriptions" checked={screen.show_descriptions} onChange={(v) => save({ show_descriptions: v })} />
        {locations.length > 1 && (
          <Field label="Location" hint="Which shop’s sold-out marks and prices this screen shows.">
            <select className="field w-auto" value={screen.location_id ?? locations.find((l) => l.is_primary)?.id}
              onChange={(e) => save({ location_id: Number(e.target.value) })}>
              {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          </Field>
        )}
        {!site?.one_shop && (
          <Toggle label="QR code to your website menu" checked={!!screen.show_qr} onChange={(v) => save({ show_qr: v })} />
        )}
        <Toggle label="Item photos in the list" checked={!!screen.show_photos} onChange={(v) => save({ show_photos: v })} />
        {menu.store.alt_language && (
          <Field label="Language">
            <Seg value={screen.language || 'primary'} onChange={(v) => save({ language: v })}
              options={[['primary', 'English'], ['alt', menu.store.alt_language], ['both', 'Both']]} />
          </Field>
        )}
        {pro ? <Toggle label="Email me if it goes offline" checked={screen.alerts !== false} onChange={(v) => save({ alerts: v })} />
          : <ProNote>An alert when this screen goes offline</ProNote>}
        <Field label="Seconds per page" hint="When the menu runs over more than one page, or there are slides.">
          <select className="field w-auto" value={screen.page_seconds} onChange={(e) => save({ page_seconds: Number(e.target.value) })}>
            {[8, 10, 15, 20, 30, 45, 60].map((n) => <option key={n} value={n}>{n} seconds</option>)}
          </select>
        </Field>
      </section>

      <section className="bg-white border border-line rounded-card">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-line">
          <h2 className="font-bold text-lg">Slides</h2>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-ghost text-sm" onClick={() => setSlideSheet({ slide: null, kind: 'announcement' })}>+ Announcement</button>
            <button type="button" className="btn btn-ghost text-sm" onClick={() => setSlideSheet({ slide: null, kind: 'image' })}>+ Picture</button>
            {pro ? <button type="button" className="btn btn-ghost text-sm" onClick={() => setSlideSheet({ slide: null, kind: 'video' })}>+ Video</button>
              : <Link to="/app/plan" className="btn btn-ghost text-sm" title="Video slides are part of Menu Control Pro">+ Video <ProChip className="ml-1" /></Link>}
          </div>
        </div>
        {slides.length === 0 && <p className="px-4 py-3 text-sm text-muted">Slides show full-screen between menu pages: a special, an event, a photo.</p>}
        <ul className="divide-y divide-line">
          {slides.map((sl, i) => (
            <li key={sl.id} className="flex items-center gap-3 px-4 py-3">
              {sl.image ? <img src={sl.image} alt="" className="w-14 h-9 object-cover rounded" /> : <span className="w-14 h-9 rounded bg-ink text-white text-xs flex items-center justify-center">Aa</span>}
              <button type="button" className="flex-1 min-w-0 text-left" onClick={() => setSlideSheet({ slide: sl, kind: sl.kind })}>
                <div className={`font-semibold truncate ${sl.is_active ? '' : 'text-muted line-through'}`}>{sl.title || ({ image: 'Picture', video: 'Video' }[sl.kind] || 'Announcement')}</div>
                <div className="text-xs text-muted">{scheduleText(sl)} · {sl.seconds}s</div>
              </button>
              <div className="flex flex-col">
                <button type="button" disabled={i === 0} className="text-muted disabled:opacity-30 px-1" aria-label="Move up"
                  onClick={async () => { const ids = slides.map((x) => x.id); [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]]; await api.orderSlides(sid, ids); refresh(); }}>▲</button>
                <button type="button" disabled={i === slides.length - 1} className="text-muted disabled:opacity-30 px-1" aria-label="Move down"
                  onClick={async () => { const ids = slides.map((x) => x.id); [ids[i + 1], ids[i]] = [ids[i], ids[i + 1]]; await api.orderSlides(sid, ids); refresh(); }}>▼</button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="bg-white border border-line rounded-card p-4 space-y-3">
        <h2 className="font-bold">Set up without a code</h2>
        <p className="text-sm text-ink-soft">
          Open this link on the screen (or the computer driving it) to connect it as <strong>{screen.name}</strong>.
          Treat it like a key: anyone with it sees what this screen shows.
        </p>
        <CopyLink url={`${window.location.origin}/tv/s/${screen.token}`} />
        <div className="flex flex-wrap gap-2 pt-1">
          <button type="button" className="btn btn-ghost" onClick={newLink}>Disconnect the screen</button>
          <button type="button" className="btn btn-danger" onClick={remove}>Remove this screen</button>
        </div>
      </section>

      <DisplaySetup open={displayOpen} saved={screen.display} reported={screen.reported} testing={testing}
        onTest={toggleTest} onClose={() => setDisplayOpen(false)} onSave={saveDisplay} />
      <SlideSheet open={!!slideSheet} screenId={sid} state={slideSheet} onClose={() => setSlideSheet(null)}
        onDone={() => { setSlideSheet(null); refresh(); }} />
    </div>
  );
}

// What the dashboard knows about the display, what the display itself
// reports, and anything that doesn't add up.
function DisplayCard({ screen, onSetUp, testing, onTest }) {
  const d = screen.display;
  const rep = screen.reported;
  const kind = d && KINDS.find((k) => k.key === d.kind)?.label;
  const warnings = d ? warningsFor(d, computeProfile(d), rep).filter((w) => w.level !== 'info') : [];
  return (
    <section className="bg-white border border-line rounded-card p-4 space-y-2">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-bold text-lg">This display</h2>
          {d ? (
            <p className="text-sm text-ink-soft">
              {[kind, [d.brand, d.model].filter(Boolean).join(' '), d.diagonal_in && `${Math.round(d.diagonal_in)}"`].filter(Boolean).join(' · ')}
              <br />{d.aspect < 1 ? 'Tall' : 'Wide'} {shapeName(d.aspect)} · text {Math.round(d.text_scale * 100)}% for {d.viewing_ft} ft
              {d.safe_margin > 0 && ` · ${Math.round(d.safe_margin * 1000) / 10}% edge margin`}{d.high_contrast && ' · contrast boost'}
              {d.platform && PLATFORMS[d.platform] && <><br />Shown through {PLATFORMS[d.platform].label}</>}
            </p>
          ) : (
            <p className="text-sm text-ink-soft">Not set up yet, so the screen follows its own window shape at the standard text size. Tell us what it is so the menu is drawn for it.</p>
          )}
        </div>
        <button type="button" className={`btn ${d ? 'btn-ghost' : 'btn-primary'} shrink-0`} onClick={onSetUp}>{d ? 'Change' : 'Set up'}</button>
      </div>
      {rep && (
        <p className="text-xs text-muted">The display’s browser reports a {rep.width}×{rep.height} window ({shapeName(rep.width / rep.height)}){rep.dpr !== 1 ? ` at ${rep.dpr}× pixels` : ''}.</p>
      )}
      {warnings.map((w) => (
        <div key={w.text} role="status" className={`rounded-lg px-3 py-2 text-sm border ${w.level === 'stop' ? 'border-red-300 bg-red-50 text-red-900' : 'border-warn/40 bg-warn/10'}`}>{w.text}</div>
      ))}
      <button type="button" className="text-sm font-semibold underline" onClick={onTest}>
        {testing ? 'Stop the test card' : 'Show the test card on the screen'}
      </button>
      {testing && <p className="text-xs text-muted">Showing on the screen for a few minutes. Check all four edge lines are visible and the circle is round.</p>}
    </section>
  );
}

function scheduleText(sl) {
  const parts = [];
  if (sl.days?.length) parts.push(sl.days.map((d) => DAYS[d]).join(', '));
  if (sl.start_time || sl.end_time) parts.push(`${sl.start_time || 'open'}–${sl.end_time || 'close'}`);
  if (sl.start_date || sl.end_date) parts.push(`${sl.start_date || '…'} to ${sl.end_date || '…'}`);
  return parts.length ? parts.join(' · ') : 'Always';
}

function Field({ label, hint, children }) {
  return (
    <div className="px-4 py-3">
      <div className="font-semibold mb-1.5">{label}</div>
      {children}
      {hint && <div className="text-xs text-muted mt-1.5">{hint}</div>}
    </div>
  );
}

function Toggle({ label, checked, onChange }) {
  return (
    <div className="flex items-center justify-between px-4 py-3">
      <span className="font-semibold">{label}</span>
      <Switch checked={checked} onChange={onChange} label={label} />
    </div>
  );
}

function Seg({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-[10px] border border-line overflow-hidden">
      {options.map(([v, label]) => (
        <button type="button" key={v} onClick={() => onChange(v)} aria-pressed={value === v}
          className={`px-3 min-h-[44px] text-sm font-semibold ${value === v ? 'bg-ink text-white' : 'bg-white text-ink-soft'}`}>{label}</button>
      ))}
    </div>
  );
}

function NameInput({ value, onSave }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <input className="field" value={v} maxLength={60} onChange={(e) => setV(e.target.value)}
      onBlur={() => { if (v.trim() && v !== value) onSave(v.trim()); }}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} />
  );
}

function CopyLink({ url }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex gap-2">
      <input className="field font-mono text-xs" readOnly value={url} onFocus={(e) => e.target.select()} aria-label="Screen link" />
      <button type="button" className="btn btn-ghost" onClick={async () => {
        try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* select it by hand */ }
      }}>{copied ? 'Copied' : 'Copy'}</button>
    </div>
  );
}

function emptySlide(kind) {
  return { kind, style: 'headline', title: '', body: '', upload_id: null, image: null, video: null, seconds: 10, is_active: true,
    start_date: '', end_date: '', days: [], start_time: '', end_time: '' };
}

const STYLES = [
  ['headline', 'Headline', 'Big words on your color.'],
  ['price', 'Price callout', 'A name and a big price, like “Two scoops $9”.'],
  ['photo_caption', 'Photo + caption', 'A photo, with words across the bottom.'],
  ['split', 'Photo beside words', 'Half photo, half words.'],
];

// How long a video is, read in the browser before it's sent.
function videoInfo(file) {
  return new Promise((resolve) => {
    const v = document.createElement('video');
    v.preload = 'metadata';
    v.onloadedmetadata = () => { resolve({ seconds: v.duration, width: v.videoWidth, height: v.videoHeight }); URL.revokeObjectURL(v.src); };
    v.onerror = () => resolve({ seconds: 0, width: 0, height: 0 });
    v.src = URL.createObjectURL(file);
  });
}

function SlideSheet({ open, screenId, state, onClose, onDone }) {
  const { pro } = usePlan();
  const [f, setF] = useState(emptySlide('announcement'));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    const sl = state?.slide;
    setF(sl ? { ...emptySlide(sl.kind), ...Object.fromEntries(Object.entries(sl).map(([k, v]) => [k, v ?? ''])), days: sl.days || [] }
      : emptySlide(state?.kind || 'announcement'));
    setError('');
    setBusy(false);
  }, [open, state]);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));

  const pick = async (file) => {
    if (!file) return;
    setBusy(true);
    setError('');
    try {
      if (f.kind === 'video') {
        const info = await videoInfo(file);
        const up = await api.uploadVideo(file, info.width, info.height);
        const seconds = Math.min(300, Math.max(3, Math.ceil(info.seconds || 10)));
        setF((x) => ({ ...x, upload_id: up.id, video: up.url, image: null, seconds }));
      } else {
        const up = await api.upload(file);
        setF((x) => ({ ...x, upload_id: up.id, image: up.url }));
      }
    } catch (err) { setError(err.message); }
    setBusy(false);
  };

  const save = async (e) => {
    e.preventDefault();
    const photoStyle = f.kind === 'announcement' && ['photo_caption', 'split'].includes(f.style);
    const body = { kind: f.kind, style: f.kind === 'announcement' ? f.style : 'headline', title: f.title || null, body: f.body || null,
      upload_id: f.kind === 'announcement' && !photoStyle ? null : f.upload_id || null,
      seconds: Number(f.seconds), is_active: f.is_active, start_date: f.start_date || null, end_date: f.end_date || null,
      days: f.days.length ? f.days : null, start_time: f.start_time || null, end_time: f.end_time || null };
    setBusy(true);
    setError('');
    try {
      if (state.slide) await api.updateSlide(state.slide.id, body);
      else await api.createSlide(screenId, body);
      onDone();
    } catch (err) { setError(err.message); setBusy(false); }
  };

  const del = async () => {
    if (!window.confirm('Delete this slide?')) return;
    await api.deleteSlide(state.slide.id);
    onDone();
  };

  const isImage = f.kind === 'image';
  const isVideo = f.kind === 'video';
  const photoStyle = f.kind === 'announcement' && ['photo_caption', 'split'].includes(f.style);
  return (
    <Sheet open={open} onClose={onClose} title={`${state?.slide ? 'Edit' : 'New'} ${isImage ? 'picture' : isVideo ? 'video' : 'announcement'}`}
      footer={<>
        {state?.slide && <button type="button" className="btn btn-danger" onClick={del}>Delete</button>}
        <span className="flex-1" />
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button type="submit" form="slide-form" className="btn btn-primary" disabled={busy}>Save</button>
      </>}>
      <form id="slide-form" onSubmit={save} className="space-y-4">
        {isVideo ? (
          <div>
            {f.video && <video src={f.video} muted loop autoPlay playsInline className="w-full rounded-lg border border-line mb-2" />}
            <label className="btn btn-ghost cursor-pointer">
              {f.video ? 'Choose another video' : 'Choose a video'}
              <input type="file" accept="video/mp4" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
            </label>
            <p className="text-xs text-muted mt-1">An MP4 up to 60 MB, from your phone, Canva or any editor. It plays without sound, filling the screen.</p>
            <label className="block mt-3">
              <span className="block text-sm font-semibold mb-1">Label <span className="font-normal text-muted">(only you see this)</span></span>
              <input className="field" value={f.title} maxLength={80} onChange={(e) => set('title', e.target.value)} />
            </label>
          </div>
        ) : isImage ? (
          <div>
            {f.image && <img src={f.image} alt="" className="w-full rounded-lg border border-line mb-2" />}
            <label className="btn btn-ghost cursor-pointer">
              {f.image ? 'Choose another picture' : 'Choose a picture'}
              <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
            </label>
            <p className="text-xs text-muted mt-1">JPEG, PNG or WebP, up to 12 MB. It fills the whole screen, so wide pictures suit wide TVs.</p>
            <label className="block mt-3">
              <span className="block text-sm font-semibold mb-1">Label <span className="font-normal text-muted">(only you see this)</span></span>
              <input className="field" value={f.title} maxLength={80} onChange={(e) => set('title', e.target.value)} />
            </label>
          </div>
        ) : (
          <>
            <fieldset>
              <legend className="block text-sm font-semibold mb-1">Style</legend>
              <div className="grid grid-cols-2 gap-2">
                {STYLES.map(([v, label, hint]) => (
                  <button key={v} type="button" onClick={() => set('style', v)} aria-pressed={f.style === v}
                    disabled={!pro && v !== 'headline' && f.style !== v}
                    className={`text-left rounded-xl border p-2.5 disabled:opacity-60 ${f.style === v ? 'border-ink ring-2 ring-ink/15 bg-white' : 'border-line bg-white/60'}`}>
                    <span className="block font-semibold text-sm">{label}{!pro && v !== 'headline' && <ProChip className="ml-1.5" />}</span>
                    <span className="block text-xs text-muted">{hint}</span>
                  </button>
                ))}
              </div>
            </fieldset>
            {!pro && <ProNote>{f.style === 'headline' ? 'Every slide style beyond Headline' : 'Changing a slide in this style'}</ProNote>}
            {photoStyle && (
              <div>
                {f.image && <img src={f.image} alt="" className="w-full max-h-48 object-cover rounded-lg border border-line mb-2" />}
                <label className="btn btn-ghost cursor-pointer">
                  {f.image ? 'Choose another photo' : 'Choose a photo'}
                  <input type="file" accept="image/jpeg,image/png,image/webp,image/gif" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
                </label>
              </div>
            )}
            <label className="block">
              <span className="block text-sm font-semibold mb-1">{f.style === 'price' ? 'Name' : 'Headline'}</span>
              <input className="field" value={f.title} maxLength={80} onChange={(e) => set('title', e.target.value)} autoFocus />
            </label>
            <label className="block">
              <span className="block text-sm font-semibold mb-1">{f.style === 'price' ? 'Price' : 'Text'}</span>
              <textarea className="field" rows={3} value={f.body} maxLength={400} onChange={(e) => set('body', e.target.value)} />
            </label>
          </>
        )}
        <label className="block">
          <span className="block text-sm font-semibold mb-1">On screen for</span>
          <select className="field" value={f.seconds} onChange={(e) => set('seconds', e.target.value)}>
            {[...new Set([5, 8, 10, 15, 20, 30, 45, 60, Number(f.seconds)])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>{n} seconds</option>)}
          </select>
          {isVideo && f.video && <span className="block text-xs text-muted mt-1">Set to the video’s length when you chose it.</span>}
        </label>
        <fieldset className="border border-line rounded-xl p-3 space-y-3">
          <legend className="text-sm font-semibold px-1">When to show it</legend>
          <div className="flex flex-wrap gap-1.5">
            {DAYS.map((d, i) => (
              <button type="button" key={d} aria-pressed={f.days.includes(i)}
                onClick={() => set('days', f.days.includes(i) ? f.days.filter((x) => x !== i) : [...f.days, i])}
                className={`px-2.5 py-1.5 rounded-lg text-sm font-semibold border ${f.days.includes(i) ? 'bg-ink text-white border-ink' : 'border-line text-ink-soft'}`}>{d}</button>
            ))}
          </div>
          <div className="text-xs text-muted -mt-1">No days picked means every day.</div>
          <div className="grid grid-cols-2 gap-2">
            <label><span className="block text-xs font-semibold mb-1">From</span><input type="time" className="field" value={f.start_time} onChange={(e) => set('start_time', e.target.value)} /></label>
            <label><span className="block text-xs font-semibold mb-1">Until</span><input type="time" className="field" value={f.end_time} onChange={(e) => set('end_time', e.target.value)} /></label>
            <label><span className="block text-xs font-semibold mb-1">Starting</span><input type="date" className="field" value={f.start_date} onChange={(e) => set('start_date', e.target.value)} /></label>
            <label><span className="block text-xs font-semibold mb-1">Ending</span><input type="date" className="field" value={f.end_date} onChange={(e) => set('end_date', e.target.value)} /></label>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold">On</span>
            <Switch checked={f.is_active} onChange={(v) => set('is_active', v)} label="Slide on" />
          </div>
        </fieldset>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </form>
    </Sheet>
  );
}
