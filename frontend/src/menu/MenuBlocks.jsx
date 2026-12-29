// The pieces every menu is drawn from — section headings and item rows —
// shared by the TV and the website menu so the two can't drift apart.
// Every size is in em: the TV sets one base size for the whole canvas and
// shrinks it to fit; the website sets it from the page width.
import { formatAmount } from './theme';

export function SectionHeading({ section, continued = false }) {
  return (
    <div className="mb-section-heading" style={{ breakInside: 'avoid', paddingTop: '0.2em', marginBottom: '0.45em' }}>
      <div style={{ fontFamily: 'var(--mb-heading)', color: 'var(--mb-primary)', fontWeight: 700,
        fontSize: '1.45em', lineHeight: 1.15 }}>
        {section.name}{continued && <span style={{ fontWeight: 400, fontSize: '0.6em', color: 'var(--mb-muted)' }}> (continued)</span>}
      </div>
      {section.name_sub && <div style={{ fontSize: '0.8em', fontStyle: 'italic', color: 'var(--mb-muted)', lineHeight: 1.2 }}>{section.name_sub}</div>}
      <div style={{ height: '0.12em', width: '2.6em', background: 'var(--mb-accent)', borderRadius: '0.06em', marginTop: '0.22em' }} />
      {section.description && !continued && (
        <div style={{ color: 'var(--mb-muted)', fontSize: '0.78em', marginTop: '0.35em' }}>{section.description}</div>
      )}
    </div>
  );
}

function Prices({ prices, soldOut }) {
  if (!prices?.length) return null;
  const single = prices.length === 1;
  return (
    <div style={{ display: 'flex', gap: '0.75em', flexShrink: 0, alignItems: 'baseline', marginLeft: 'auto',
      color: soldOut ? 'var(--mb-muted)' : 'var(--mb-primary)', fontWeight: 700, whiteSpace: 'nowrap' }}>
      {prices.map((p, i) => (
        <span key={i}>
          {p.label && <span style={{ fontWeight: 400, fontSize: '0.72em', color: 'var(--mb-muted)', marginRight: '0.3em',
            textTransform: single ? 'none' : 'uppercase', letterSpacing: single ? 0 : '0.04em' }}>{p.label}</span>}
          {formatAmount(p.amount)}
        </span>
      ))}
    </div>
  );
}

export function Pill({ children, tone = 'accent' }) {
  const bg = tone === 'accent' ? 'var(--mb-accent)' : tone === 'soon' ? 'var(--mb-primary)' : 'var(--mb-muted)';
  return (
    <span style={{ display: 'inline-block', background: bg, color: '#fff', fontWeight: 700, fontSize: '0.58em',
      letterSpacing: '0.06em', textTransform: 'uppercase', padding: '0.18em 0.55em', borderRadius: '0.35em',
      verticalAlign: '0.2em', marginLeft: '0.45em', lineHeight: 1.3, whiteSpace: 'nowrap' }}>
      {children}
    </span>
  );
}

export function ItemRow({ item, showDescription = true, allergenLabels = null, showPhoto = false }) {
  const sold = item.is_sold_out;
  // The photo has a fixed size, so the TV can measure a row before it loads.
  const photo = showPhoto && item.photo;
  return (
    <div className="mb-item" style={{ breakInside: 'avoid', padding: '0.28em 0', opacity: sold ? 0.6 : 1,
      display: photo ? 'flex' : 'block', gap: '0.6em', alignItems: 'flex-start' }}>
      {photo && <img src={item.photo} alt="" style={{ width: '3.2em', height: '3.2em', objectFit: 'cover', borderRadius: '0.35em', flexShrink: 0 }} />}
      <div style={{ flex: 1, minWidth: 0 }}>
      {/* Wraps: when the name and the prices don't fit on one line (several
          sizes in a narrow column), the prices drop below, right-aligned. */}
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'baseline', columnGap: '0.6em', rowGap: '0.05em' }}>
        <div style={{ flex: '1 1 6em', minWidth: 0 }}>
          {item.is_featured && !sold && <span aria-label="Featured" style={{ color: 'var(--mb-accent)', marginRight: '0.25em' }}>★</span>}
          <span style={{ fontWeight: 700, textDecoration: sold ? 'line-through' : 'none' }}>{item.name}</span>
          {sold ? <Pill tone="muted">Sold out</Pill>
            : item.is_coming_soon ? <Pill tone="soon">Coming soon</Pill>
              : item.tags.map((t) => <Pill key={t}>{t}</Pill>)}
        </div>
        <Prices prices={item.prices} soldOut={sold} />
      </div>
      {item.name_sub && <div style={{ fontSize: '0.8em', fontStyle: 'italic', color: 'var(--mb-muted)' }}>{item.name_sub}</div>}
      {showDescription && item.description && (
        <div style={{ color: 'var(--mb-muted)', fontSize: '0.78em', marginTop: '0.1em' }}>{item.description}</div>
      )}
      {item.calories && (
        <div style={{ color: 'var(--mb-muted)', fontSize: '0.68em', marginTop: '0.1em' }}>{item.calories} cal</div>
      )}
      {allergenLabels && item.allergens?.length > 0 && (
        <div style={{ color: 'var(--mb-muted)', fontSize: '0.68em', marginTop: '0.15em' }}>
          Contains: {item.allergens.map((a) => allergenLabels[a] || a).join(', ')}
        </div>
      )}
      </div>
    </div>
  );
}

export function FeaturedCard({ item }) {
  return (
    <div style={{ background: 'color-mix(in oklab, var(--mb-accent) 12%, var(--mb-bg))', borderRadius: '0.5em',
      padding: '0.7em 0.9em', borderLeft: '0.22em solid var(--mb-accent)', minWidth: 0,
      display: 'flex', gap: '0.8em', alignItems: 'center' }}>
      {item.photo && (
        <img src={item.photo} alt="" style={{ width: '4.6em', height: '4.6em', objectFit: 'cover', borderRadius: '0.4em', flexShrink: 0 }} />
      )}
      <div style={{ minWidth: 0, flex: 1 }}>
      <div style={{ fontSize: '0.62em', fontWeight: 700, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--mb-accent)' }}>
        {item.is_coming_soon ? 'Coming soon' : 'Featured'}
      </div>
      <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, fontSize: '1.3em', color: 'var(--mb-primary)', lineHeight: 1.15, marginTop: '0.1em' }}>
        {item.name}
      </div>
      {item.name_sub && <div style={{ fontSize: '0.85em', fontStyle: 'italic', color: 'var(--mb-muted)' }}>{item.name_sub}</div>}
      {item.description && <div style={{ color: 'var(--mb-muted)', fontSize: '0.8em', marginTop: '0.2em' }}>{item.description}</div>}
      {item.calories && <div style={{ color: 'var(--mb-muted)', fontSize: '0.7em', marginTop: '0.15em' }}>{item.calories} cal</div>}
      {item.prices?.length > 0 && (
        <div style={{ marginTop: '0.3em' }}><Prices prices={item.prices} /></div>
      )}
      </div>
    </div>
  );
}
