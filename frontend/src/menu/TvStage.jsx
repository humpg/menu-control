import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { FeaturedCard, ItemRow, SectionHeading } from './MenuBlocks';
import { resolveTheme, themeVars } from './theme';
import { localize } from './lang';

// The TV picture. It is drawn on a canvas 1920 px along its long side, in
// the display's own shape, and scaled to whatever screen it lands on, so
// the layout comes out the same on a 32" and a 75" TV and the fitting below
// is deterministic. The shape comes from the display setup (screen.display,
// see lib/displays.js); without one, from the TV's own window.
//
// Fitting: every heading and item is measured once, at full size, in a
// column of the real width. The menu is then packed into columns at
// shrinking sizes until it fits on one page. Text never gets bigger as it
// shrinks, so heights scale at most linearly and the packing is
// conservative: what fits on paper fits on screen. If it still doesn't fit
// at the smallest readable size, the menu runs over several pages.
const CANVAS = { landscape: [1920, 1080], portrait: [1080, 1920] };
const LONG = 1920;
const PAD = 64;
const GAP = 56;
const BASE_PX = 34;
const SCALES = [1, 0.93, 0.86, 0.8];
const HEADER_H = 128;
const FADE_MS = 900;

// The canvas for this screen in this box: [width, height].
export function canvasSize(screen, boxW, boxH) {
  const fromAspect = (a) => (a >= 1 ? [LONG, Math.round(LONG / a)] : [Math.round(LONG * a), LONG]);
  if (screen.display?.aspect) return fromAspect(screen.display.aspect);
  if (screen.orientation === 'portrait' || screen.orientation === 'landscape') return CANVAS[screen.orientation];
  if (!boxW || !boxH) return CANVAS.landscape;
  const turned = screen.rotate === 90 || screen.rotate === 270;
  const a = turned ? boxH / boxW : boxW / boxH;
  return fromAspect(Math.min(4, Math.max(0.25, a)));
}

function frame(screen, W, H, base) {
  const margin = screen.display?.safe_margin || 0;
  return { padX: Math.round(PAD + margin * W), padY: Math.round(PAD + margin * H),
    headerH: Math.round(HEADER_H * Math.max(1, base / BASE_PX)) };
}

// The corner QR code (screen setting show_qr) and the strip kept clear for it.
const QR_SIZE = 190;
const qrRoom = (payload) => (payload.screen.show_qr && payload.qr_url ? QR_SIZE + GAP * 0.5 : 0);

function QrCorner({ url, padX, padY }) {
  const [src, setSrc] = useState('');
  useEffect(() => {
    let live = true;
    import('qrcode').then((QR) => QR.toDataURL(url, { margin: 1, width: 400, errorCorrectionLevel: 'M' }))
      .then((d) => { if (live) setSrc(d); }).catch(() => {});
    return () => { live = false; };
  }, [url]);
  if (!src) return null;
  return (
    <div style={{ position: 'absolute', right: padX, bottom: padY, display: 'flex', alignItems: 'center', gap: 18 }}>
      <div style={{ textAlign: 'right', fontSize: 26, lineHeight: 1.2, color: 'var(--mb-muted)', fontFamily: 'var(--mb-body)' }}>
        Today’s menu<br />and allergens
      </div>
      <img src={src} alt="" style={{ width: QR_SIZE, height: QR_SIZE, background: '#fff', padding: 10, borderRadius: 12 }} />
    </div>
  );
}

function featuredOf(menu, max) {
  const out = [];
  for (const s of menu.sections) for (const i of s.items) if (i.is_featured && !i.is_sold_out && out.length < max) out.push(i);
  return out;
}

function pack(blocks, height, s) {
  const cols = [];
  let col = [];
  let used = 0;
  let section = null;
  const flush = () => { cols.push(col); col = []; used = 0; };
  blocks.forEach((b, i) => {
    if (b.type === 'heading') {
      section = b;
      const next = blocks[i + 1];
      const need = (b.h + (next?.type === 'item' ? next.h : 0)) * s;
      if (col.length && used + need > height) flush();
      col.push(b);
      used += b.h * s;
    } else {
      if (col.length && used + b.h * s > height) {
        flush();
        col.push({ ...section, continued: true, key: `${section.key}-c${i}` });
        used += section.hCont * s;
      }
      col.push(b);
      used += b.h * s;
    }
  });
  if (col.length) flush();
  return cols;
}

// Measures the menu and works out the pages for one canvas shape.
function useMenuPages(payload, W, H) {
  const { screen, menu } = payload;
  const theme = resolveTheme(menu.store.theme);
  const ratio = W / H;
  const columns = screen.columns || (ratio < 1 ? 2 : ratio >= 2.2 ? 4 : 3);
  const base = BASE_PX * (theme.scale / 100) * (screen.display?.text_scale || 1);
  const { padX, padY, headerH } = frame(screen, W, H, base);
  const colWidth = (W - padX * 2 - GAP * (columns - 1)) / columns;
  const featured = screen.layout === 'featured' ? featuredOf(menu, ratio >= 1 ? 3 : 2) : [];
  const measureRef = useRef(null);
  const [layout, setLayout] = useState(null);
  const signature = JSON.stringify([menu, screen, W, H]);

  useLayoutEffect(() => {
    let cancelled = false;
    const run = () => {
      const root = measureRef.current;
      if (!root || cancelled) return;
      const heights = {};
      // offsetHeight, not getBoundingClientRect: the canvas is scaled, and
      // this wants the unscaled layout size. +1 covers its rounding.
      root.querySelectorAll('[data-measure]').forEach((el) => { heights[el.dataset.measure] = el.offsetHeight + 1; });
      const blocks = [];
      for (const s of menu.sections) {
        blocks.push({ type: 'heading', key: `s${s.id}`, section: s, h: heights[`s${s.id}`] || 0, hCont: heights[`c${s.id}`] || 0 });
        for (const it of s.items) blocks.push({ type: 'item', key: `i${it.id}`, item: it, h: heights[`i${it.id}`] || 0 });
      }
      const bandH = featured.length ? (heights.band || 0) + GAP * 0.6 : 0;
      const top = (screen.show_header ? headerH : 0) + qrRoom(payload);
      let chosen = null;
      for (const s of SCALES) {
        const cols = pack(blocks, H - padY * 2 - top - bandH * s, s);
        if (cols.length <= columns) { chosen = { scale: s, pages: [cols] }; break; }
      }
      if (!chosen) {
        const s = SCALES[SCALES.length - 1];
        const cols = pack(blocks, H - padY * 2 - top - bandH * s, s);
        const pages = [];
        for (let i = 0; i < cols.length; i += columns) pages.push(cols.slice(i, i + columns));
        chosen = { scale: s, pages };
      }
      setLayout({ ...chosen, columns, featured, signature });
    };
    // Fonts change heights; measure only once they're in.
    (document.fonts?.ready || Promise.resolve()).then(() => requestAnimationFrame(run));
    return () => { cancelled = true; };
  }, [signature]); // eslint-disable-line react-hooks/exhaustive-deps

  const measurer = (
    <div ref={measureRef} aria-hidden style={{ position: 'absolute', left: -20000, top: 0, visibility: 'hidden', pointerEvents: 'none',
      fontSize: base, fontFamily: 'var(--mb-body)', lineHeight: 'var(--mb-line)' }}>
      <div style={{ width: colWidth }}>
        {menu.sections.map((s) => (
          <div key={s.id}>
            <div data-measure={`s${s.id}`} style={{ display: 'flow-root' }}><SectionHeading section={s} /></div>
            <div data-measure={`c${s.id}`} style={{ display: 'flow-root' }}><SectionHeading section={s} continued /></div>
            {s.items.map((it) => (
              <div key={it.id} data-measure={`i${it.id}`} style={{ display: 'flow-root' }}>
                <ItemRow item={it} showDescription={screen.show_descriptions} showPhoto={screen.show_photos} />
              </div>
            ))}
          </div>
        ))}
      </div>
      {featured.length > 0 && (
        <div data-measure="band" style={{ width: W - padX * 2, display: 'flow-root' }}><FeaturedBand items={featured} /></div>
      )}
    </div>
  );
  // While a changed menu is being re-measured, the last layout stays on
  // screen (a frame or two of the old one) rather than the TV going blank
  // every time something is marked sold out.
  return { layout, measurer, base, W, H };
}

function FeaturedBand({ items }) {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))`, gap: '0.8em' }}>
      {items.map((i) => <FeaturedCard key={i.id} item={i} />)}
    </div>
  );
}

function MenuPage({ payload, layout, page, base, W, H }) {
  const { screen, menu } = payload;
  const cols = layout.pages[page] || [];
  const { padX, padY, headerH } = frame(screen, W, H, base);
  return (
    <div style={{ position: 'absolute', inset: 0, padding: `${padY}px ${padX}px`, display: 'flex', flexDirection: 'column',
      fontSize: base * layout.scale, fontFamily: 'var(--mb-body)', lineHeight: 'var(--mb-line)', color: 'var(--mb-text)' }}>
      {screen.show_header && (
        <div style={{ height: headerH, flexShrink: 0, display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 28, height: headerH - 24, minWidth: 0 }}>
            {menu.store.logo && <img src={menu.store.logo} alt="" style={{ height: '100%', maxWidth: 420, objectFit: 'contain' }} />}
            <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, color: 'var(--mb-primary)', fontSize: 66 * (base / BASE_PX), lineHeight: 1.05 }}>
              {menu.store.name}
            </div>
          </div>
          {layout.pages.length > 1 && (
            <div style={{ fontSize: 24, color: 'var(--mb-muted)', fontFamily: 'var(--mb-body)', paddingTop: 18 }}>
              {page + 1} / {layout.pages.length}
            </div>
          )}
        </div>
      )}
      {layout.featured.length > 0 && (
        <div style={{ marginBottom: GAP * 0.6 * layout.scale }}><FeaturedBand items={layout.featured} /></div>
      )}
      {qrRoom(payload) > 0 && <QrCorner url={payload.qr_url} padX={padX} padY={padY} />}
      {cols.length === 0 ? (
        <div style={{ margin: 'auto', color: 'var(--mb-muted)', fontSize: 40 }}>The menu is on its way.</div>
      ) : (
        <div style={{ display: 'flex', gap: GAP, flex: 1, minHeight: 0, overflow: 'hidden', marginBottom: qrRoom(payload) }}>
          {Array.from({ length: layout.columns }, (_, c) => (
            <div key={c} style={{ flex: '1 1 0', minWidth: 0 }}>
              {(cols[c] || []).map((b) => (b.type === 'heading'
                ? <div key={b.key} style={{ display: 'flow-root' }}><SectionHeading section={b.section} continued={b.continued} /></div>
                : <div key={b.key} style={{ display: 'flow-root' }}><ItemRow item={b.item} showDescription={screen.show_descriptions} showPhoto={screen.show_photos} /></div>))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

const FILL = { position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' };

function SlideText({ slide, base, color = 'var(--mb-bg)', align = 'center' }) {
  return (
    <>
      {slide.title && <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, fontSize: base * 3, lineHeight: 1.08, color }}>{slide.title}</div>}
      {slide.body && <div style={{ fontFamily: 'var(--mb-body)', fontSize: base * 1.45, lineHeight: 1.35, marginTop: 24, whiteSpace: 'pre-line', color, textAlign: align }}>{slide.body}</div>}
    </>
  );
}

function SlideCard({ slide, base, screen }) {
  if (slide.kind === 'image') return <img src={slide.image} alt="" style={FILL} />;
  if (slide.kind === 'video') return <video src={slide.video} autoPlay muted loop playsInline style={FILL} />;
  const pad = PAD * 2 + (screen.display?.safe_margin || 0) * LONG;
  if (slide.style === 'photo_caption' && slide.image) {
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        <img src={slide.image} alt="" style={FILL} />
        <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, padding: `${pad * 1.6}px ${pad}px ${pad}px`,
          background: 'linear-gradient(to top, rgba(0,0,0,0.78), rgba(0,0,0,0))' }}>
          <SlideText slide={slide} base={base} color="#fff" align="left" />
        </div>
      </div>
    );
  }
  if (slide.style === 'split' && slide.image) {
    const tall = screen.orientation === 'portrait';
    return (
      <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: tall ? 'column' : 'row' }}>
        <div style={{ position: 'relative', flex: 1 }}><img src={slide.image} alt="" style={FILL} /></div>
        <div style={{ flex: 1, background: 'var(--mb-primary)', display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: pad }}>
          <div style={{ height: 8, width: 120, background: 'var(--mb-accent)', borderRadius: 4, marginBottom: 32 }} />
          <SlideText slide={slide} base={base} align="left" />
        </div>
      </div>
    );
  }
  if (slide.style === 'price') {
    return (
      <div style={{ position: 'absolute', inset: 0, background: 'var(--mb-bg)', display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center', textAlign: 'center', padding: pad }}>
        {slide.title && <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, fontSize: base * 2.6, color: 'var(--mb-primary)', lineHeight: 1.1 }}>{slide.title}</div>}
        {slide.body && (
          <div style={{ marginTop: 44, background: 'var(--mb-accent)', color: '#fff', fontFamily: 'var(--mb-heading)', fontWeight: 700,
            fontSize: base * 3.4, lineHeight: 1, padding: '0.25em 0.6em', borderRadius: '0.3em', whiteSpace: 'pre-line' }}>{slide.body}</div>
        )}
      </div>
    );
  }
  return (
    <div style={{ position: 'absolute', inset: 0, background: 'var(--mb-primary)', color: 'var(--mb-bg)', display: 'flex',
      flexDirection: 'column', alignItems: 'center', justifyContent: 'center', textAlign: 'center',
      padding: PAD * 2 + (screen.display?.safe_margin || 0) * LONG }}>
      {slide.title && <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, fontSize: base * 3.2, lineHeight: 1.08 }}>{slide.title}</div>}
      <div style={{ height: 8, width: 140, background: 'var(--mb-accent)', borderRadius: 4, margin: '40px 0' }} />
      {slide.body && <div style={{ fontFamily: 'var(--mb-body)', fontSize: base * 1.5, lineHeight: 1.35, maxWidth: '80%', whiteSpace: 'pre-line' }}>{slide.body}</div>}
    </div>
  );
}

// Plays the sequence: every menu page, then every slide, round again.
// The incoming card sits underneath and the outgoing one fades away on
// top of it, so the screen never flashes to black between cards.
function Player({ payload, W, H }) {
  const { layout, measurer, base } = useMenuPages(payload, W, H);
  const sequence = useMemo(() => {
    if (!layout) return [];
    const seq = layout.pages.map((_, i) => ({ key: `p${i}`, page: i, seconds: payload.screen.page_seconds }));
    for (const s of payload.slides) seq.push({ key: `s${s.id}`, slide: s, seconds: s.seconds });
    return seq;
  }, [layout, payload]);
  const [at, setAt] = useState(0);
  const [leaving, setLeaving] = useState(null);
  const current = sequence.length ? sequence[at % sequence.length] : null;

  useEffect(() => {
    if (sequence.length < 2 || !current) return undefined;
    const t = setTimeout(() => {
      setLeaving(current);
      setAt((n) => (n + 1) % sequence.length);
    }, current.seconds * 1000);
    return () => clearTimeout(t);
  }, [current, sequence.length]);

  useEffect(() => {
    if (!leaving) return undefined;
    const t = setTimeout(() => setLeaving(null), FADE_MS);
    return () => clearTimeout(t);
  }, [leaving]);

  const render = (card) => (card.slide
    ? <SlideCard slide={card.slide} base={base} screen={payload.screen} />
    : <MenuPage payload={payload} layout={layout} page={card.page} base={base} W={W} H={H} />);

  return (
    <>
      {measurer}
      {current && <div key={current.key} style={{ position: 'absolute', inset: 0 }}>{render(current)}</div>}
      {leaving && leaving.key !== current?.key && layout && (
        <div key={`leaving-${leaving.key}`} style={{ position: 'absolute', inset: 0, background: 'var(--mb-bg)',
          animation: `mb-fade-out ${FADE_MS}ms ease forwards` }}>
          {render(leaving.page !== undefined && leaving.page >= layout.pages.length ? { ...leaving, page: 0 } : leaving)}
        </div>
      )}
    </>
  );
}

// Contrast boost (projectors, bright rooms): secondary text and rules drawn
// close to full strength instead of faded.
const CONTRAST = {
  '--mb-muted': 'color-mix(in oklab, var(--mb-text) 90%, var(--mb-bg))',
  '--mb-rule': 'color-mix(in oklab, var(--mb-text) 45%, var(--mb-bg))',
};

// The edge-and-shape test card, shown when the owner asks for it from the
// dashboard. Four edge lines (at the very edge, 2.5% and 5% in) show how
// much of the picture the display cuts off; the circle should look round;
// the numbers say what shape the menu is drawn in and what the browser
// window really is.
function TestCard({ W, H, screen }) {
  const lines = [[0, '#E4572E', 'Edge'], [0.025, '#F2C14E', '2.5%'], [0.05, '#2F8F5B', '5%']];
  const margin = screen.display?.safe_margin || 0;
  const r = Math.min(W, H) * 0.28;
  return (
    <div style={{ position: 'absolute', inset: 0, background: '#14161A', color: '#fff', fontFamily: 'Inter, system-ui, sans-serif' }}>
      {lines.map(([f, color, label]) => (
        <div key={label} style={{ position: 'absolute', left: f * W, top: f * H, right: f * W, bottom: f * H, border: `6px solid ${color}` }}>
          <span style={{ position: 'absolute', top: 8, left: 14, fontSize: 26, fontWeight: 700, color }}>{label}</span>
        </div>
      ))}
      {margin > 0 && (
        <div style={{ position: 'absolute', left: margin * W, top: margin * H, right: margin * W, bottom: margin * H,
          border: '3px dashed #fff', opacity: 0.6 }} />
      )}
      <div style={{ position: 'absolute', left: W / 2 - r, top: H / 2 - r, width: r * 2, height: r * 2, borderRadius: '50%',
        border: '6px solid #fff' }} />
      <div style={{ position: 'absolute', left: 0, right: 0, top: '50%', transform: 'translateY(-50%)', textAlign: 'center' }}>
        <div style={{ fontSize: 56, fontWeight: 700 }}>Test card</div>
        <div style={{ fontSize: 30, marginTop: 12, opacity: 0.85 }}>Drawn as {W}×{H}</div>
        {window.location.pathname.startsWith('/tv') && (
          <div style={{ fontSize: 30, opacity: 0.85 }}>This window: {window.innerWidth}×{window.innerHeight} at {window.devicePixelRatio || 1}×</div>
        )}
        <div style={{ fontSize: 26, marginTop: 18, opacity: 0.7, maxWidth: '70%', margin: '18px auto 0' }}>
          Every edge line should show. The circle should be round. {margin > 0 ? 'The dashed line is where the menu stops.' : ''}
        </div>
      </div>
    </div>
  );
}

// Fills its parent with the scaled canvas. Used full-screen on the TV and
// in a small box for the dashboard preview.
export default function TvStage({ payload: raw }) {
  // The screen's language setting, applied once for everything below.
  const payload = useMemo(() => ({ ...raw, menu: localize(raw.menu, raw.screen.language) }), [raw]);
  const box = useRef(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const rotate = payload.screen.rotate || 0;
  const turned = rotate === 90 || rotate === 270;
  const [W, H] = canvasSize(payload.screen, size.w, size.h);
  const fitW = turned ? H : W;
  const fitH = turned ? W : H;
  const k = size.w && size.h ? Math.min(size.w / fitW, size.h / fitH) : 0;

  return (
    <div ref={box} style={{ position: 'relative', width: '100%', height: '100%', overflow: 'hidden',
      background: resolveTheme(payload.menu.store.theme).background }}>
      {k > 0 && (
        <div style={{ ...themeVars(payload.menu.store.theme), ...(payload.screen.display?.high_contrast ? CONTRAST : {}),
          position: 'absolute', left: '50%', top: '50%', width: W, height: H,
          transform: `translate(-50%, -50%) rotate(${rotate}deg) scale(${k})`, transformOrigin: 'center center',
          background: 'var(--mb-bg)', overflow: 'hidden' }}>
          {payload.test_pattern ? <TestCard W={W} H={H} screen={payload.screen} /> : <Player payload={payload} W={W} H={H} />}
        </div>
      )}
    </div>
  );
}
