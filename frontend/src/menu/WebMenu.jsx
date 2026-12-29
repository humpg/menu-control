import { useMemo, useState } from 'react';
import { FeaturedCard, ItemRow, SectionHeading } from './MenuBlocks';
import { resolveTheme, themeVars } from './theme';
import { hasSecondLanguage, localize } from './lang';

// The menu as it sits on a website: the same headings, rows, featured cards
// and theme as the TV (MenuBlocks, theme.js), laid out to the page's width
// instead of a fixed screen. Columns are CSS columns of about 19em, so a
// phone gets one and a wide page gets up to `maxColumns`.
//
// Options (all optional), from the embed snippet or the menu page:
//   sectionId     one section only
//   featuredOnly  just the featured items, as cards
//   maxColumns    1–3
//   descriptions  false hides item descriptions
//   allergens     'off' | 'show' (a "Contains" line) | 'filter' (and a
//                 picker that hides what a customer needs to avoid)
//   heading       show the shop's name on top
//   theme         overrides merged over the shop's own theme
//   transparent   no background, so the host page shows through
//   photos        item photos beside each row (featured cards always show theirs)
//   lang          'alt' to start in the shop's second language
export default function WebMenu({ menu: source, options = {} }) {
  const {
    sectionId = null, featuredOnly = false, maxColumns = 3, descriptions = true,
    allergens = 'off', heading = false, theme: overrides = {}, transparent = false, photos = true, lang: startLang = 'primary',
  } = options;
  const theme = resolveTheme({ ...source.store.theme, ...overrides });
  const [avoid, setAvoid] = useState([]);
  const [lang, setLang] = useState(startLang === 'alt' ? 'alt' : 'primary');
  const twoLanguages = hasSecondLanguage(source);
  const menu = useMemo(() => localize(source, twoLanguages ? lang : 'primary'), [source, lang, twoLanguages]);

  const sections = useMemo(() => {
    let list = menu.sections;
    if (sectionId != null) list = list.filter((s) => s.id === sectionId);
    if (avoid.length) {
      list = list.map((s) => ({ ...s, items: s.items.filter((i) => !i.allergens.some((a) => avoid.includes(a))) }));
    }
    return list.filter((s) => s.items.length);
  }, [menu, sectionId, avoid]);

  const hiddenCount = avoid.length
    ? menu.sections.filter((s) => sectionId == null || s.id === sectionId)
      .reduce((n, s) => n + s.items.filter((i) => i.allergens.some((a) => avoid.includes(a))).length, 0)
    : 0;
  const featured = sections.flatMap((s) => s.items).filter((i) => i.is_featured && !i.is_sold_out);
  const usedAllergens = useMemo(() => {
    const seen = new Set();
    for (const s of menu.sections) for (const i of s.items) i.allergens.forEach((a) => seen.add(a));
    return Object.keys(menu.allergen_labels).filter((a) => seen.has(a));
  }, [menu]);
  const labels = allergens === 'off' ? null : menu.allergen_labels;

  return (
    <div style={{ ...themeVars(theme), fontFamily: 'var(--mb-body)', color: 'var(--mb-text)', lineHeight: 'var(--mb-line)',
      background: transparent ? 'transparent' : 'var(--mb-bg)', padding: transparent ? 0 : '1.25em',
      fontSize: `calc(clamp(15px, 0.85rem + 0.35vw, 19px) * var(--mb-scale))` }}>
      {heading && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6em', marginBottom: '0.6em' }}>
          {menu.store.logo && <img src={menu.store.logo} alt="" style={{ height: '3.2em', maxWidth: '12em', objectFit: 'contain' }} />}
          <div style={{ fontFamily: 'var(--mb-heading)', fontWeight: 700, color: 'var(--mb-primary)', fontSize: '2em', lineHeight: 1.1 }}>
            {menu.store.name}
          </div>
        </div>
      )}

      {twoLanguages && (
        <div role="group" aria-label="Language" style={{ display: 'flex', gap: '0.3em', marginBottom: '0.8em', fontSize: '0.85em' }}>
          {[['primary', 'English'], ['alt', menu.store.alt_language]].map(([v, label]) => (
            <button key={v} type="button" onClick={() => setLang(v)} aria-pressed={lang === v}
              style={{ font: 'inherit', fontWeight: 700, cursor: 'pointer', padding: '0.25em 0.8em', borderRadius: '999px',
                border: '1px solid var(--mb-primary)', background: lang === v ? 'var(--mb-primary)' : 'transparent',
                color: lang === v ? 'var(--mb-bg)' : 'var(--mb-primary)' }}>{label}</button>
          ))}
        </div>
      )}

      {allergens === 'filter' && usedAllergens.length > 0 && (
        <AllergenPicker labels={menu.allergen_labels} options={usedAllergens} avoid={avoid} setAvoid={setAvoid} hidden={hiddenCount} />
      )}

      {featuredOnly ? (
        featured.length ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(14em, 1fr))', gap: '0.8em' }}>
            {featured.map((i) => <FeaturedCard key={i.id} item={i} />)}
          </div>
        ) : <Empty>Nothing featured right now.</Empty>
      ) : sections.length ? (
        <div style={{ columnWidth: maxColumns === 1 ? 'auto' : '19em', columnCount: maxColumns, columnGap: '2.5em' }}>
          {sections.map((s) => (
            <div key={s.id} style={{ marginBottom: '1.2em' }}>
              {/* The heading travels with the first item, so a column never
                  ends on a heading with nothing under it. */}
              <div style={{ breakInside: 'avoid' }}>
                <SectionHeading section={s} />
                <ItemRow item={s.items[0]} showDescription={descriptions} allergenLabels={labels} showPhoto={photos} />
              </div>
              {s.items.slice(1).map((i) => <ItemRow key={i.id} item={i} showDescription={descriptions} allergenLabels={labels} showPhoto={photos} />)}
            </div>
          ))}
        </div>
      ) : (
        <Empty>{avoid.length ? 'Nothing on the menu avoids all of those. Ask us — we may be able to help.' : 'The menu is on its way.'}</Empty>
      )}
    </div>
  );
}

function Empty({ children }) {
  return <div style={{ color: 'var(--mb-muted)', padding: '1em 0' }}>{children}</div>;
}

function AllergenPicker({ labels, options, avoid, setAvoid, hidden }) {
  const toggle = (a) => setAvoid(avoid.includes(a) ? avoid.filter((x) => x !== a) : [...avoid, a]);
  const names = avoid.map((a) => labels[a]);
  const list = names.length < 3 ? names.join(' or ') : `${names.slice(0, -1).join(', ')} or ${names[names.length - 1]}`;
  return (
    <div style={{ border: '1px solid var(--mb-rule)', borderRadius: '0.6em', padding: '0.8em 0.9em', marginBottom: '1.2em',
      background: avoid.length ? 'color-mix(in oklab, var(--mb-primary) 6%, var(--mb-bg))' : 'transparent' }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.6em' }}>
        <div style={{ fontWeight: 700, color: 'var(--mb-primary)', flex: 1 }}>I need to avoid</div>
        {avoid.length > 0 && (
          <button type="button" onClick={() => setAvoid([])}
            style={{ font: 'inherit', fontSize: '0.8em', cursor: 'pointer', background: 'none', border: 0, padding: 0,
              color: 'var(--mb-primary)', textDecoration: 'underline' }}>Clear</button>
        )}
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4em', marginTop: '0.5em' }}>
        {options.map((a) => {
          const on = avoid.includes(a);
          return (
            <button key={a} type="button" onClick={() => toggle(a)} aria-pressed={on}
              style={{ font: 'inherit', fontSize: '0.85em', cursor: 'pointer', padding: '0.35em 0.8em', borderRadius: '999px',
                border: `1px solid ${on ? 'var(--mb-primary)' : 'var(--mb-rule)'}`,
                background: on ? 'var(--mb-primary)' : 'transparent', color: on ? 'var(--mb-bg)' : 'var(--mb-text)' }}>
              {on ? '✓ ' : ''}{labels[a]}
            </button>
          );
        })}
      </div>
      {avoid.length > 0 && (
        <div role="status" style={{ marginTop: '0.6em', fontSize: '0.85em', fontWeight: 600, color: 'var(--mb-text)' }}>
          {hidden > 0
            ? `Showing what has no ${list}. ${hidden} item${hidden === 1 ? '' : 's'} hidden.`
            : `Nothing on the menu has ${list}.`}
        </div>
      )}
      <div style={{ color: 'var(--mb-muted)', fontSize: '0.75em', marginTop: '0.5em' }}>
        Based on our recipes. Shared equipment means we can't rule out cross-contact, so please tell us about allergies when you order.
      </div>
    </div>
  );
}
