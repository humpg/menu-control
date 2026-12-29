import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import { FONTS } from '../menu/theme';
import Switch from '../components/Switch';
import MenuQr from '../components/MenuQr';

// "Put your menu on your website": choose how it looks, copy one line,
// paste it into Squarespace, Wix, WordPress, Shopify or a hand-built page.
// The preview below is the real embed, in a real frame.
const DEFAULTS = { section: '', featured: false, columns: 3, descriptions: true, allergens: 'off', heading: false,
  accent: '', heading_font: '', transparent: false, photos: true, lang: 'primary' };

export default function Website() {
  const { data: menu } = useQuery({ queryKey: ['menu'], queryFn: api.menu });
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.locations });
  const [loc, setLoc] = useState('');
  const [o, setO] = useState(DEFAULTS);
  const set = (k, v) => setO((x) => ({ ...x, [k]: v }));

  const attrs = useMemo(() => {
    const a = [];
    if (o.section) a.push(['section', o.section]);
    if (o.featured) a.push(['featured', '1']);
    if (o.columns !== 3) a.push(['columns', String(o.columns)]);
    if (!o.descriptions) a.push(['descriptions', '0']);
    if (o.allergens !== 'off') a.push(['allergens', o.allergens]);
    if (o.heading) a.push(['heading', '1']);
    if (o.accent) a.push(['accent', o.accent]);
    if (o.heading_font) a.push(['heading_font', o.heading_font]);
    if (o.transparent) a.push(['transparent', '1']);
    if (!o.photos) a.push(['photos', '0']);
    if (o.lang === 'alt') a.push(['lang', 'alt']);
    return a;
  }, [o]);

  if (!menu) return <p className="text-muted">Loading…</p>;
  const origin = window.location.origin;
  const pid = loc || menu.store.public_id;
  const query = new URLSearchParams(attrs).toString();
  const script = `<script src="${origin}/embed.js" data-menu="${pid}"${attrs.map(([k, v]) => ` data-${k.replace('_', '-')}="${v}"`).join('')}></script>`;
  const iframe = `<iframe src="${origin}/embed/menu/${pid}${query ? `?${query}` : ''}" title="Menu" style="width:100%;height:900px;border:0"></iframe>`;
  const pageLink = `${origin}/m/${pid}`;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Website</h1>
        <p className="text-sm text-muted mt-1">
          Put this menu on your own website. It uses the same look as your in-store menus and updates by itself:
          mark something sold out and it changes on the website within 30 seconds.
        </p>
      </div>

      <section className="bg-white border border-line rounded-card divide-y divide-line">
        {locations.length > 1 && (
          <Row label="Location" hint="Each location’s website menu shows its own sold-out marks and prices.">
            <select className="field" value={loc || menu.store.public_id} onChange={(e) => setLoc(e.target.value)}>
              {locations.map((l) => <option key={l.id} value={l.public_id}>{l.name}</option>)}
            </select>
          </Row>
        )}
        <Row label="What to show">
          <select className="field" value={o.featured ? 'featured' : o.section}
            onChange={(e) => { const v = e.target.value; setO((x) => ({ ...x, featured: v === 'featured', section: v === 'featured' ? '' : v })); }}>
            <option value="">The whole menu</option>
            <option value="featured">Only featured items</option>
            {menu.sections.map((s) => <option key={s.id} value={String(s.id)}>Only “{s.name}”</option>)}
          </select>
        </Row>
        <Row label="Allergens">
          <select className="field" value={o.allergens} onChange={(e) => set('allergens', e.target.value)}>
            <option value="off">Don't show</option>
            <option value="show">Show what each item contains</option>
            <option value="filter">Show, and let customers filter them out</option>
          </select>
        </Row>
        <Row label="Columns, at most">
          <select className="field" value={o.columns} onChange={(e) => set('columns', Number(e.target.value))}>
            <option value={1}>1</option><option value={2}>2</option><option value={3}>3</option>
          </select>
        </Row>
        <ToggleRow label="Item descriptions" checked={o.descriptions} onChange={(v) => set('descriptions', v)} />
        <ToggleRow label="Item photos" hint="Beside each item that has one. Featured items always show theirs." checked={o.photos} onChange={(v) => set('photos', v)} />
        {menu.store.alt_language && (
          <Row label="Start in" hint="Customers can switch languages either way.">
            <select className="field" value={o.lang} onChange={(e) => set('lang', e.target.value)}>
              <option value="primary">English</option>
              <option value="alt">{menu.store.alt_language}</option>
            </select>
          </Row>
        )}
        <ToggleRow label="Shop name on top" hint="Off if your page already has its own heading." checked={o.heading} onChange={(v) => set('heading', v)} />
        <ToggleRow label="No background" hint="Lets your website's own background show through." checked={o.transparent} onChange={(v) => set('transparent', v)} />
        <Row label="Match your website" hint="Leave as they are to use your menu's own look.">
          <div className="flex flex-wrap gap-2 items-center">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={!!o.accent} onChange={(e) => set('accent', e.target.checked ? (menu.store.theme.accent || '#E4572E') : '')} />
              Accent color
            </label>
            {o.accent && <input type="color" value={o.accent} onChange={(e) => set('accent', e.target.value.toUpperCase())} aria-label="Accent color" />}
            <select className="field w-auto" value={o.heading_font} onChange={(e) => set('heading_font', e.target.value)} aria-label="Heading font">
              <option value="">Heading font: the menu's own</option>
              {Object.entries(FONTS).map(([k, f]) => <option key={k} value={k}>{f.label}</option>)}
            </select>
          </div>
        </Row>
      </section>

      <Snippet title="Paste this into your website" code={script}
        note="In Squarespace use a Code block, in Wix an Embed Code element, in WordPress a Custom HTML block. It sizes itself to the menu." />
      <Snippet title="If your website builder removes scripts" code={iframe}
        note="A plain frame instead. It can't size itself, so adjust the height to fit." />
      <Snippet title="Your menu as its own page" code={pageLink}
        note="For a QR code on the counter, or the link in your Instagram or Google profile." link={pageLink} />
      <MenuQr url={pageLink} shop={menu.store.name} />

      <section>
        <div className="text-xs uppercase tracking-widest font-bold text-muted mb-2">Preview</div>
        <div className="rounded-card border border-line p-3"
          style={{ background: o.transparent ? 'repeating-conic-gradient(#eee 0 25%, #fff 0 50%) 0 0 / 18px 18px' : 'white' }}>
          <Preview key={query} src={`/embed/menu/${pid}?${query}${query ? '&' : ''}eid=preview`} />
        </div>
      </section>
    </div>
  );
}

function Preview({ src }) {
  const [h, setH] = useState(480);
  useEffect(() => {
    const on = (e) => {
      if (e.origin === window.location.origin && e.data?.source === 'menuboard-embed' && e.data.eid === 'preview') setH(e.data.height);
    };
    window.addEventListener('message', on);
    return () => window.removeEventListener('message', on);
  }, []);
  return <iframe title="Website menu preview" src={src} style={{ width: '100%', height: h, border: 0, display: 'block' }} />;
}

function Row({ label, hint, children }) {
  return (
    <div className="px-4 py-3">
      <div className="font-semibold mb-1.5">{label}</div>
      {children}
      {hint && <div className="text-xs text-muted mt-1.5">{hint}</div>}
    </div>
  );
}

function ToggleRow({ label, hint, checked, onChange }) {
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <div className="flex-1">
        <div className="font-semibold">{label}</div>
        {hint && <div className="text-xs text-muted">{hint}</div>}
      </div>
      <Switch checked={checked} onChange={onChange} label={label} />
    </div>
  );
}

function Snippet({ title, code, note, link }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* select by hand */ }
  };
  return (
    <section className="bg-white border border-line rounded-card p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-bold">{title}</h2>
        <div className="flex gap-3">
          {link && <a href={link} target="_blank" rel="noreferrer" className="text-sm font-semibold underline">Open</a>}
          <button type="button" onClick={copy} className="text-sm font-semibold underline">{copied ? 'Copied' : 'Copy'}</button>
        </div>
      </div>
      <pre className="mt-2 text-xs bg-paper border border-line rounded-[10px] p-3 whitespace-pre-wrap break-all font-mono">{code}</pre>
      <p className="text-xs text-muted mt-2">{note}</p>
    </section>
  );
}
