// Today's menu as an Instagram story: a 1080×1920 picture drawn on a canvas
// in the browser, from the menu customers see right now (the public menu,
// so sold-out items, hours and each location's marks are already applied),
// in the shop's own colors, fonts and logo.
//
// Drawn with the canvas API rather than copied from the TV's web page:
// copying HTML into a picture is unreliable on iPhone Safari (fonts and
// photos go missing), and a story wants its own layout anyway, with big
// text for a phone held at arm's length.
//
// Instagram lays its own controls over a story: the account name along the
// top and the reply bar along the bottom. Nothing important goes there.
import { FONTS, formatAmount, resolveTheme } from '../menu/theme';

export const STORY_W = 1080;
export const STORY_H = 1920;
const SIDE = 84;
const TOP = 210;               // under Instagram's account line
const FOOT_H = 330;            // the band at the bottom, behind the reply bar
const MORE_H = 70;

// "#rrggbb" a share of the way from b to a (the TV's --mb-muted, by hand,
// since canvas doesn't know color-mix everywhere yet).
function mix(a, b, share) {
  const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [x, y] = [p(a), p(b)];
  return `#${x.map((v, i) => Math.round(v * share + y[i] * (1 - share)).toString(16).padStart(2, '0')).join('')}`;
}

function pricesText(prices) {
  if (!prices?.length) return '';
  return prices.map((p) => (p.label ? `${p.label} ${formatAmount(p.amount)}` : formatAmount(p.amount))).join('  ·  ');
}

// Lines of `text` no wider than `max` in the current font, at most `limit`
// of them; a cut-off last line ends in an ellipsis.
function wrap(ctx, text, max, limit = 99) {
  const words = String(text || '').split(/\s+/).filter(Boolean);
  const lines = [];
  let line = '';
  for (const w of words) {
    const next = line ? `${line} ${w}` : w;
    if (ctx.measureText(next).width <= max || !line) line = next;
    else { lines.push(line); line = w; }
  }
  if (line) lines.push(line);
  if (lines.length <= limit) return lines;
  const out = lines.slice(0, limit);
  let last = out[limit - 1];
  while (last && ctx.measureText(`${last}…`).width > max) last = last.slice(0, -1).trimEnd();
  out[limit - 1] = `${last}…`;
  return out;
}

// What goes on the story, in order: featured items first (when the whole
// menu is chosen), then each section's items. Sold-out items are left out:
// a story is read once, and says what there is today.
export function storyContent(menu, { sectionId = 'all' } = {}) {
  const sections = menu.sections.filter((s) => sectionId === 'all' || String(s.id) === String(sectionId));
  const keep = (i) => !i.is_sold_out;
  const featured = sectionId === 'all' ? sections.flatMap((s) => s.items.filter((i) => i.is_featured && keep(i))) : [];
  const shown = new Set(featured.map((i) => i.id));
  const rest = sections.map((s) => ({ name: s.name, items: s.items.filter((i) => keep(i) && !shown.has(i.id)) }))
    .filter((s) => s.items.length);
  return { featured, sections: rest };
}

export function defaultTitle(menu, opts) {
  const c = storyContent(menu, opts);
  if (opts?.sectionId && opts.sectionId !== 'all') return `Today’s ${menu.sections.find((s) => String(s.id) === String(opts.sectionId))?.name || 'menu'}`;
  return c.featured.length ? 'Today’s specials' : 'On the menu today';
}

// The fonts the picture needs, loaded before drawing (a canvas doesn't wait
// for them, and would quietly use a fallback).
export async function loadStoryFonts(theme) {
  const t = resolveTheme(theme);
  const stacks = [FONTS[t.heading_font].stack, FONTS[t.body_font].stack];
  try {
    await Promise.all(stacks.flatMap((s) => [document.fonts.load(`700 60px ${s}`), document.fonts.load(`400 40px ${s}`)]));
  } catch { /* draw with what there is */ }
}

export function loadImage(src) {
  return new Promise((resolve) => {
    if (!src) { resolve(null); return; }
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

// Draw the story onto `canvas` (any size; it's set to 1080×1920).
// opts: { title, sectionId, prices, dateText, link, logo (a loaded Image) }
export function drawStory(canvas, menu, opts = {}) {
  canvas.width = STORY_W;
  canvas.height = STORY_H;
  const ctx = canvas.getContext('2d');
  const t = resolveTheme(menu.store.theme);
  const head = FONTS[t.heading_font].stack;
  const body = FONTS[t.body_font].stack;
  const muted = mix(t.text, t.background, 0.62);
  const W = STORY_W - SIDE * 2;
  const showPrices = opts.prices !== false;
  ctx.textBaseline = 'alphabetic';

  ctx.fillStyle = t.background;
  ctx.fillRect(0, 0, STORY_W, STORY_H);

  // The shop: its logo, or its name.
  let y = TOP;
  if (opts.logo) {
    const s = Math.min(640 / opts.logo.width, 190 / opts.logo.height, 1.5);
    const w = opts.logo.width * s;
    const h = opts.logo.height * s;
    ctx.drawImage(opts.logo, (STORY_W - w) / 2, y, w, h);
    y += h + 44;
  } else {
    ctx.fillStyle = t.primary;
    ctx.textAlign = 'center';
    ctx.font = `700 68px ${head}`;
    for (const l of wrap(ctx, menu.store.name, W, 2)) { y += 72; ctx.fillText(l, STORY_W / 2, y); }
    y += 40;
  }
  ctx.fillStyle = t.accent;
  ctx.fillRect(STORY_W / 2 - 60, y, 120, 8);
  y += 70;

  ctx.textAlign = 'center';
  if (opts.dateText) {
    ctx.fillStyle = t.accent;
    ctx.font = `700 40px ${body}`;
    ctx.fillText(opts.dateText.toUpperCase(), STORY_W / 2, y);
    y += 24;
  }
  ctx.fillStyle = t.primary;
  ctx.font = `700 92px ${head}`;
  for (const l of wrap(ctx, opts.title || defaultTitle(menu, opts), W, 2)) { y += 104; ctx.fillText(l, STORY_W / 2, y); }
  y += 56;

  // The list, fitted: a short list drawn larger, a long one smaller, and if it still
  // doesn't fit, end with "+ N more".
  const bottom = STORY_H - FOOT_H - 40;
  const { featured, sections } = storyContent(menu, opts);
  const rows = [
    ...featured.map((i) => ({ kind: 'featured', item: i })),
    ...sections.flatMap((s, n) => [
      ...((sections.length > 1 || featured.length) ? [{ kind: 'heading', text: s.name, first: n === 0 && !featured.length }] : []),
      ...s.items.map((i) => ({ kind: 'item', item: i })),
    ]),
  ];
  const sizes = (k) => ({
    featName: Math.round(60 * k), featDesc: Math.round(36 * k), heading: Math.round(38 * k),
    name: Math.round(48 * k), price: Math.round(44 * k), gap: Math.round(30 * k),
  });
  const measure = (row, z) => {
    if (row.kind === 'heading') return z.heading + z.gap * (row.first ? 1 : 2.2);
    if (row.kind === 'featured') {
      ctx.font = `400 ${z.featDesc}px ${body}`;
      const desc = row.item.description ? wrap(ctx, row.item.description, W, 2).length : 0;
      return z.featName * 1.15 + desc * z.featDesc * 1.3 + z.gap * 1.4 + (row.item.is_coming_soon ? z.featDesc * 1.3 : 0);
    }
    return z.name * 1.2 + z.gap * 0.55;
  };
  let z = sizes(1);
  let take = rows.length;
  for (const k of [1.35, 1.15, 1, 0.9, 0.8]) {
    z = sizes(k);
    const total = rows.reduce((h, r) => h + measure(r, z), 0);
    if (y + total <= bottom) { take = rows.length; break; }
    take = 0;
    let h = MORE_H;
    while (take < rows.length && y + h + measure(rows[take], z) <= bottom) { h += measure(rows[take], z); take += 1; }
  }
  // Don't end on a heading with nothing under it.
  while (take > 0 && rows[take - 1].kind === 'heading') take -= 1;

  const priceW = (item, px) => {
    if (!showPrices) return 0;
    const p = pricesText(item.prices);
    if (!p) return 0;
    ctx.font = `700 ${px}px ${body}`;
    return ctx.measureText(p).width;
  };
  const nameLine = (item, namePx, nameFont, pricePx, yy, color) => {
    const pw = priceW(item, pricePx);
    const room = W - (pw ? pw + 36 : 0);
    ctx.textAlign = 'left';
    ctx.fillStyle = color;
    ctx.font = `700 ${namePx}px ${nameFont}`;
    ctx.fillText(wrap(ctx, item.name, room, 1)[0] || '', SIDE, yy);
    if (pw) {
      ctx.textAlign = 'right';
      ctx.fillStyle = t.accent;
      ctx.font = `700 ${pricePx}px ${body}`;
      ctx.fillText(pricesText(item.prices), STORY_W - SIDE, yy);
    }
  };
  for (const row of rows.slice(0, take)) {
    if (row.kind === 'heading') {
      y += row.first ? 0 : z.gap * 1.2;
      y += z.heading;
      ctx.textAlign = 'left';
      ctx.fillStyle = muted;
      ctx.font = `700 ${z.heading}px ${body}`;
      ctx.fillText(row.text.toUpperCase(), SIDE, y);
      ctx.fillStyle = mix(t.text, t.background, 0.16);
      ctx.fillRect(SIDE, y + z.gap * 0.45, W, 3);
      y += z.gap;
    } else if (row.kind === 'featured') {
      y += z.featName * 1.15;
      nameLine(row.item, z.featName, head, z.price * 1.15, y, t.primary);
      if (row.item.is_coming_soon) {
        y += z.featDesc * 1.3;
        ctx.textAlign = 'left';
        ctx.fillStyle = t.accent;
        ctx.font = `700 ${z.featDesc}px ${body}`;
        ctx.fillText('COMING SOON', SIDE, y);
      }
      if (row.item.description) {
        ctx.textAlign = 'left';
        ctx.fillStyle = muted;
        ctx.font = `400 ${z.featDesc}px ${body}`;
        for (const l of wrap(ctx, row.item.description, W, 2)) { y += z.featDesc * 1.3; ctx.fillText(l, SIDE, y); }
      }
      y += z.gap * 1.4;
    } else {
      y += z.name * 1.2;
      nameLine(row.item, z.name, body, z.price, y, t.text);
      if (row.item.is_coming_soon) {
        // A small "soon" after the name, in the accent.
        ctx.font = `700 ${z.name}px ${body}`;
        const nw = Math.min(ctx.measureText(row.item.name).width, W - priceW(row.item, z.price) - 36);
        ctx.textAlign = 'left';
        ctx.fillStyle = t.accent;
        ctx.font = `700 ${Math.round(z.name * 0.6)}px ${body}`;
        ctx.fillText('  SOON', SIDE + nw, y);
      }
      y += z.gap * 0.55;
    }
  }
  const left = rows.slice(take).filter((r) => r.kind !== 'heading').length;
  if (left > 0) {
    y += 54;
    ctx.textAlign = 'left';
    ctx.fillStyle = muted;
    ctx.font = `700 ${Math.round(z.name * 0.8)}px ${body}`;
    ctx.fillText(`+ ${left} more on our menu`, SIDE, y);
  }

  // The band at the bottom: where to see the rest.
  ctx.fillStyle = t.primary;
  ctx.fillRect(0, STORY_H - FOOT_H, STORY_W, FOOT_H);
  ctx.textAlign = 'center';
  ctx.fillStyle = mix('#ffffff', t.primary, 0.75);
  ctx.font = `400 36px ${body}`;
  ctx.fillText('Full menu and allergens', STORY_W / 2, STORY_H - FOOT_H + 92);
  if (opts.link) {
    ctx.fillStyle = '#ffffff';
    ctx.font = `700 44px ${body}`;
    ctx.fillText(wrap(ctx, opts.link, W, 1)[0], STORY_W / 2, STORY_H - FOOT_H + 152);
  }
  return { shown: take, left };
}

export function storyBlob(canvas) {
  return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('The picture couldn’t be made.'))), 'image/jpeg', 0.92));
}

// "Thursday, November 5", in the shop's own time zone.
export function shopDate(timezone) {
  try {
    return new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric', timeZone: timezone || undefined }).format(new Date());
  } catch {
    return new Intl.DateTimeFormat('en-US', { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date());
  }
}
