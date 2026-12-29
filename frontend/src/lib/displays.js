// What a shop's display might be, and how that turns into drawing choices.
//
// The lists are common series, not every model number: within a series the
// things that matter here (picture shape, size, how it opens a web page)
// are the same. Anything not listed is covered by "Not listed", where the
// owner types the size. The drawing choices worked out at the bottom are
// what gets saved, so editing these lists never changes an existing screen.

// How each kind of system opens a web page. `browser`:
//   'yes'      built in
//   'install'  needs a free browser app first
//   'none'     can't open web pages at all; needs a stick or computer
export const PLATFORMS = {
  tizen: { label: 'Samsung (Tizen)', browser: 'yes',
    how: 'Open the Internet app (on the Home row or under Apps), select the address bar and type the address.' },
  webos: { label: 'LG (webOS)', browser: 'yes',
    how: 'Open the Web Browser app (on the Home row or under Apps), select the address bar and type the address.' },
  googletv: { label: 'Google TV', browser: 'install',
    how: 'Google TV has no web browser built in. Search Google Play on the TV for a browser app and install it, then open the address in it.' },
  fireos: { label: 'Fire TV', browser: 'install',
    how: 'Install Amazon’s Silk Browser from the Appstore (search “Silk”), open it and type the address.' },
  roku: { label: 'Roku', browser: 'none',
    how: 'Roku can’t open web pages. Plug a Fire TV Stick or a small computer into a spare HDMI port and show the menu from that.' },
  smartcast: { label: 'Vizio SmartCast', browser: 'none',
    how: 'Vizio’s SmartCast can’t open web pages. Plug a Fire TV Stick or a small computer into a spare HDMI port and show the menu from that.' },
  tvos: { label: 'Apple TV', browser: 'none',
    how: 'Apple TV has no web browser. Use a Fire TV Stick or a small computer instead.' },
  signage: { label: 'Commercial display', browser: 'yes',
    how: 'Commercial displays can usually open a web address by themselves at start-up. Look in the display’s settings for a URL launcher or web browser, and set it to the address.' },
  computer: { label: 'Computer', browser: 'yes',
    how: 'Open Chrome or Edge, go to the address, then go full screen: F11 on Windows, Control-Command-F on a Mac. Set the computer never to sleep.' },
};

export const KINDS = [
  { key: 'tv', label: 'TV', blurb: 'A television, smart or not.' },
  { key: 'monitor', label: 'Computer monitor', blurb: 'A screen plugged into a computer or a streaming stick.' },
  { key: 'projector', label: 'Projector', blurb: 'Shown on a wall or a screen.' },
];

export const CONNECTIONS = {
  built_in: { label: 'Its own apps', blurb: 'The TV opens the web page itself.' },
  stick: { label: 'A streaming stick or box', blurb: 'Fire TV, Google TV, Roku, Apple TV…' },
  computer: { label: 'A computer', blurb: 'A laptop, mini PC or Raspberry Pi plugged in.' },
};

export const STICKS = [
  { id: 'fire-stick', label: 'Fire TV Stick or Fire TV Cube', platform: 'fireos' },
  { id: 'google-tv', label: 'Chromecast with Google TV or Google TV Streamer', platform: 'googletv' },
  { id: 'roku-stick', label: 'Roku stick or box', platform: 'roku' },
  { id: 'apple-tv', label: 'Apple TV', platform: 'tvos' },
];

const UHD = [3840, 2160];
const FHD = [1920, 1080];

// TVs by brand and series. All are 16:9.
export const TVS = [
  { id: 'samsung-crystal', brand: 'Samsung', series: 'Crystal UHD', platform: 'tizen', sizes: [43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'samsung-qled', brand: 'Samsung', series: 'QLED (Q60, Q70, Q80…)', platform: 'tizen', sizes: [43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'samsung-frame', brand: 'Samsung', series: 'The Frame', platform: 'tizen', sizes: [32, 43, 50, 55, 65, 75, 85], res: UHD,
    note: 'The 32" Frame is Full HD, which makes no difference to the menu.' },
  { id: 'samsung-signage', brand: 'Samsung', series: 'Business display (QM, QB, QH…)', platform: 'signage', sizes: [32, 43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'lg-uhd', brand: 'LG', series: 'UHD (UQ, UR, UT…)', platform: 'webos', sizes: [43, 50, 55, 65, 70, 75, 86], res: UHD },
  { id: 'lg-oled', brand: 'LG', series: 'OLED (B, C, G…)', platform: 'webos', sizes: [42, 48, 55, 65, 77, 83], res: UHD,
    note: 'OLED panels can burn in a menu that never moves. Add a slide or two so the picture changes now and then.' },
  { id: 'lg-signage', brand: 'LG', series: 'Business display (UH5, UL3, UR…)', platform: 'signage', sizes: [43, 49, 50, 55, 65, 75, 86], res: UHD },
  { id: 'sony-bravia', brand: 'Sony', series: 'Bravia (Google TV)', platform: 'googletv', sizes: [43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'tcl-google', brand: 'TCL', series: 'Google TV models', platform: 'googletv', sizes: [43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'tcl-roku', brand: 'TCL', series: 'Roku TV models', platform: 'roku', sizes: [32, 40, 43, 50, 55, 65, 75], res: UHD },
  { id: 'hisense-google', brand: 'Hisense', series: 'Google TV models', platform: 'googletv', sizes: [43, 50, 55, 65, 75, 85], res: UHD },
  { id: 'hisense-roku', brand: 'Hisense', series: 'Roku TV models', platform: 'roku', sizes: [32, 40, 43, 50, 55, 65, 75], res: UHD },
  { id: 'vizio', brand: 'Vizio', series: 'SmartCast TVs', platform: 'smartcast', sizes: [32, 40, 43, 50, 55, 65, 75], res: UHD },
  { id: 'amazon-fire', brand: 'Amazon', series: 'Fire TV (Omni, 4-Series…)', platform: 'fireos', sizes: [43, 50, 55, 65, 75], res: UHD },
  { id: 'insignia-fire', brand: 'Insignia / Toshiba', series: 'Fire TV Edition', platform: 'fireos', sizes: [32, 43, 50, 55, 65, 75], res: UHD },
  { id: 'roku-tv', brand: 'Roku / onn. / Sharp / Philips', series: 'Roku TV models', platform: 'roku', sizes: [32, 43, 50, 55, 65, 75], res: UHD },
];

// Monitors by size and resolution; the brand makes no difference here.
export const MONITORS = [
  { id: 'm22-fhd', label: '22" Full HD', diagonal: 22, res: FHD },
  { id: 'm24-fhd', label: '24" Full HD', diagonal: 24, res: FHD },
  { id: 'm24-wuxga', label: '24" 1920×1200 (16:10)', diagonal: 24, res: [1920, 1200] },
  { id: 'm27-qhd', label: '27" QHD 2560×1440', diagonal: 27, res: [2560, 1440] },
  { id: 'm27-uhd', label: '27" 4K', diagonal: 27, res: UHD },
  { id: 'm32-uhd', label: '32" 4K', diagonal: 32, res: UHD },
  { id: 'm34-uw', label: '34" ultrawide 3440×1440', diagonal: 34, res: [3440, 1440] },
  { id: 'm49-suw', label: '49" super ultrawide 5120×1440', diagonal: 49, res: [5120, 1440] },
];

// Projectors by native resolution: the picture shape follows it; the size
// depends on the wall, so it's always asked for.
export const PROJECTORS = [
  { id: 'p-1080', label: 'Full HD 1080p (1920×1080)', res: FHD },
  { id: 'p-wuxga', label: 'WUXGA (1920×1200)', res: [1920, 1200] },
  { id: 'p-wxga', label: 'WXGA (1280×800)', res: [1280, 800] },
  { id: 'p-xga', label: 'XGA (1024×768), older and square-ish', res: [1024, 768] },
  { id: 'p-4k', label: '4K (3840×2160)', res: UHD },
];

export const SHAPES = [
  { key: '16:9', label: '16:9 (most TVs)', ratio: 16 / 9 },
  { key: '16:10', label: '16:10', ratio: 16 / 10 },
  { key: '4:3', label: '4:3 (older)', ratio: 4 / 3 },
  { key: '21:9', label: '21:9 ultrawide', ratio: 64 / 27 },
  { key: '32:9', label: '32:9 super ultrawide', ratio: 32 / 9 },
];

export const DISTANCES = [
  { ft: 3, label: 'Right up close', hint: 'About 3 ft: on a counter or by a till' },
  { ft: 7, label: 'Across the counter', hint: 'About 7 ft' },
  { ft: 12, label: 'Across the room', hint: 'About 12 ft' },
  { ft: 22, label: 'From far away', hint: '20 ft or more: a big room or a window' },
];

export const DEFAULT_DISTANCE = { tv: 12, monitor: 3, projector: 22 };

// Text is drawn so its height is the same share of the viewer's view from
// the distance they stand: a 55" TV seen from 10 ft is the reference
// (text_scale 1). Long side of the picture L, distance D, same units:
//   text_scale = 0.3994 × D ÷ L, kept to 0.7–1.8.
// The constant is the reference case worked through: 0.3994 × 120 ÷ 47.94 = 1.
const TEXT_K = 0.3994;
export const TEXT_MIN = 0.7;
export const TEXT_MAX = 1.8;

export function wideRatio({ res_width, res_height, width_in, height_in, shape }) {
  if (res_width && res_height) return Math.max(res_width, res_height) / Math.min(res_width, res_height);
  if (width_in && height_in) return Math.max(width_in, height_in) / Math.min(width_in, height_in);
  const s = SHAPES.find((x) => x.key === shape);
  return s ? s.ratio : 16 / 9;
}

export function longSideIn({ width_in, height_in, diagonal_in }, ratio) {
  if (width_in && height_in) return Math.max(width_in, height_in);
  if (diagonal_in) return (diagonal_in * ratio) / Math.sqrt(1 + ratio * ratio);
  return null;
}

export function shapeName(ratio) {
  const w = ratio >= 1 ? ratio : 1 / ratio;
  const near = SHAPES.find((s) => Math.abs(s.ratio - w) / s.ratio < 0.02);
  return near ? near.key : `${w.toFixed(2)}:1`;
}

// From what the owner chose to what the TV draws with.
export function computeProfile(d) {
  const wide = wideRatio(d);
  const L = longSideIn(d, wide);
  const raw = L ? (TEXT_K * d.viewing_ft * 12) / L : 1;
  const text_scale = Math.round(Math.min(TEXT_MAX, Math.max(TEXT_MIN, raw)) * 100) / 100;
  return {
    aspect: Math.round((d.mount === 'portrait' ? 1 / wide : wide) * 10000) / 10000,
    text_scale,
    safe_margin: d.safe_margin || 0,
    high_contrast: !!d.high_contrast,
    clamped: L ? (raw > TEXT_MAX ? 'max' : raw < TEXT_MIN ? 'min' : null) : null,
    long_side_in: L,
  };
}

export function platformFor(d) {
  if (d.connection === 'computer') return 'computer';
  if (d.connection === 'stick') return STICKS.find((s) => s.id === d.stick)?.platform || null;
  if (d.kind === 'tv' && d.catalog_id) return TVS.find((t) => t.id === d.catalog_id)?.platform || null;
  return null;
}

// Things the owner should know before relying on this setup.
export function warningsFor(d, profile, reported) {
  const out = [];
  const platform = PLATFORMS[platformFor(d)];
  if (platform?.browser === 'none') out.push({ level: 'stop', text: platform.how });
  if (d.kind === 'tv' && d.connection === 'built_in' && !d.catalog_id) {
    out.push({ level: 'info', text: 'If the TV has a web browser app, use that. If not, plug in a Fire TV Stick or a small computer.' });
  }
  if (profile.clamped === 'max') out.push({ level: 'info', text: 'For this size and distance the text is already at its largest. Fewer items per screen, or a bigger screen, will read better.' });
  if (d.kind === 'projector') out.push({ level: 'info', text: 'Projected pictures wash out in daylight. Contrast boost is on; a light background with dark text reads best.' });
  if (reported) {
    const seen = reported.width / reported.height;
    const set = profile.aspect;
    if (Math.abs(seen - set) / set > 0.05) {
      const flipped = (seen < 1) !== (set < 1);
      out.push({ level: 'warn', text: flipped
        ? `The display reports a ${seen < 1 ? 'tall' : 'wide'} picture (${reported.width}×${reported.height}), but it’s set up as ${set < 1 ? 'tall' : 'wide'}. Check how it’s mounted, or use Rotate.`
        : `The display’s browser reports ${reported.width}×${reported.height} (${shapeName(seen)}), but it’s set up as ${shapeName(set)}. Show the test card to check, and look for a “Fit to screen” or “Just scan” picture size setting on the TV.` });
    }
  }
  return out;
}
