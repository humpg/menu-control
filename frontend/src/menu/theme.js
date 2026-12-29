// A store's look, as CSS variables on the element that holds its menu —
// never on <html>, so the dashboard can show any store's menu (or two at
// once) without changing its own look. The TV and the website menu both
// read these, which is half of why they match.
import '@fontsource/inter/400.css';
import '@fontsource/inter/700.css';
import '@fontsource/nunito/400.css';
import '@fontsource/nunito/700.css';
import '@fontsource/carlito/400.css';
import '@fontsource/carlito/700.css';
import '@fontsource/lora/400.css';
import '@fontsource/lora/700.css';
import '@fontsource/playfair-display/400.css';
import '@fontsource/playfair-display/700.css';
import '@fontsource/merriweather/400.css';
import '@fontsource/merriweather/700.css';
import '@fontsource/montserrat/400.css';
import '@fontsource/montserrat/700.css';
import '@fontsource/gelasio/400.css';
import '@fontsource/gelasio/700.css';

// Keys match backend app/menu.py FONTS.
export const FONTS = {
  inter: { label: 'Inter', stack: '"Inter", system-ui, sans-serif' },
  nunito: { label: 'Nunito', stack: '"Nunito", system-ui, sans-serif' },
  carlito: { label: 'Carlito', stack: '"Carlito", "Calibri", sans-serif' },
  montserrat: { label: 'Montserrat', stack: '"Montserrat", system-ui, sans-serif' },
  lora: { label: 'Lora', stack: '"Lora", Georgia, serif' },
  playfair: { label: 'Playfair Display', stack: '"Playfair Display", Georgia, serif' },
  merriweather: { label: 'Merriweather', stack: '"Merriweather", Georgia, serif' },
  gelasio: { label: 'Gelasio', stack: '"Gelasio", Georgia, serif' },
};

export const THEME_DEFAULTS = {
  primary: '#1F2A44', accent: '#E4572E', background: '#FAFAF7', text: '#2A2A2A',
  heading_font: 'inter', body_font: 'inter', scale: 100, line_height: 1.35,
};

const HEX = /^#[0-9A-Fa-f]{6}$/;

export function resolveTheme(theme = {}) {
  const t = { ...THEME_DEFAULTS };
  for (const k of ['primary', 'accent', 'background', 'text']) if (HEX.test(theme[k] || '')) t[k] = theme[k];
  for (const k of ['heading_font', 'body_font']) if (FONTS[theme[k]]) t[k] = theme[k];
  if (Number.isFinite(theme.scale)) t.scale = Math.min(140, Math.max(70, theme.scale));
  if (Number.isFinite(theme.line_height)) t.line_height = Math.min(2, Math.max(1.1, theme.line_height));
  return t;
}

export function themeVars(theme) {
  const t = resolveTheme(theme);
  return {
    '--mb-primary': t.primary,
    '--mb-accent': t.accent,
    '--mb-bg': t.background,
    '--mb-text': t.text,
    '--mb-muted': `color-mix(in oklab, ${t.text} 62%, ${t.background})`,
    '--mb-rule': `color-mix(in oklab, ${t.text} 16%, ${t.background})`,
    '--mb-heading': FONTS[t.heading_font].stack,
    '--mb-body': FONTS[t.body_font].stack,
    '--mb-line': String(t.line_height),
    '--mb-scale': String(t.scale / 100),
  };
}

export function formatAmount(amount) {
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(2);
}
