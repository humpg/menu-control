import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import TvStage from '../menu/TvStage';

// What runs on the TV. Open /tv in the TV's browser once:
//  - not paired yet → it shows a code to type into the dashboard;
//  - paired → it shows the menu and asks every 5 s whether anything
//    changed (an empty 304 when nothing has).
// It keeps the last menu it got, so a dropped connection or a restart with
// no internet still shows the menu rather than a blank screen.
const TOKEN_KEY = 'mb_screen_token';
const CACHE_KEY = 'mb_screen_cache';
const POLL_MS = 5_000;
const MAX_BACKOFF_MS = 30_000;
const STALE_RELOAD_MS = 2 * 60_000;
const ROUTINE_RELOAD_MS = 4 * 60 * 60_000;

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* full or blocked: run from memory */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* ignore */ } },
};

function readCache(token) {
  try {
    const c = JSON.parse(store.get(CACHE_KEY) || 'null');
    return c && c.token === token ? c : null;
  } catch { return null; }
}

// Reload only once the server answers, so a TV never reloads itself into
// a "can't connect" page it can't get out of.
async function safeReload() {
  try {
    const r = await fetch('/api/health', { cache: 'no-store' });
    if (r.ok) window.location.reload();
  } catch { /* still offline: keep showing what we have */ }
}

function useTvBasics() {
  useEffect(() => {
    document.title = 'Menu';
    document.body.style.cursor = 'none';
    document.body.style.overflow = 'hidden';
    let lock = null;
    const wake = async () => {
      try { lock = await navigator.wakeLock?.request('screen'); } catch { /* not offered */ }
    };
    wake();
    // Lets a TV that restarts with no internet still open this page and
    // show its saved menu (public/tv-sw.js; it only ever covers /tv).
    navigator.serviceWorker?.register('/tv-sw.js', { scope: '/tv' }).catch(() => {});
    const onVis = () => { if (document.visibilityState === 'visible') wake(); };
    document.addEventListener('visibilitychange', onVis);
    const routine = setTimeout(safeReload, ROUTINE_RELOAD_MS);
    return () => {
      document.removeEventListener('visibilitychange', onVis);
      clearTimeout(routine);
      lock?.release?.();
      document.body.style.cursor = '';
      document.body.style.overflow = '';
    };
  }, []);
}

export default function Tv() {
  const { token: linkToken } = useParams();
  const nav = useNavigate();
  useTvBasics();

  // A /tv/s/<token> link pairs this TV directly (the dashboard's "open on
  // this device"); the token is kept and the address tidied to /tv.
  useEffect(() => {
    if (linkToken) {
      store.set(TOKEN_KEY, linkToken);
      nav('/tv', { replace: true });
    }
  }, [linkToken, nav]);

  const [token, setToken] = useState(() => linkToken || store.get(TOKEN_KEY));
  const unpair = useCallback(() => {
    store.del(TOKEN_KEY);
    store.del(CACHE_KEY);
    setToken(null);
  }, []);
  const paired = useCallback((t) => { store.set(TOKEN_KEY, t); setToken(t); }, []);

  return (
    <div style={{ position: 'fixed', inset: 0, background: '#111' }} onDoubleClick={() => document.documentElement.requestFullscreen?.()}>
      {token ? <Screen key={token} token={token} onUnpaired={unpair} /> : <Pairing onPaired={paired} />}
    </div>
  );
}

function Screen({ token, onUnpaired }) {
  const [payload, setPayload] = useState(() => readCache(token)?.payload || null);
  const etag = useRef(readCache(token)?.etag || null);
  const lastOk = useRef(Date.now());

  useEffect(() => {
    let stop = false;
    let timer = null;
    let delay = POLL_MS;
    const tick = async () => {
      try {
        // The window size goes along with every check, so the dashboard
        // can tell the owner what shape this display really draws in.
        const headers = { 'X-Display': `${window.innerWidth}x${window.innerHeight}@${Math.round((window.devicePixelRatio || 1) * 100) / 100}` };
        if (etag.current) headers['If-None-Match'] = etag.current;
        const r = await fetch(`/api/tv/screen/${encodeURIComponent(token)}`, { headers, cache: 'no-store' });
        if (r.status === 404) { onUnpaired(); return; }
        if (r.status === 200) {
          const body = await r.json();
          etag.current = r.headers.get('ETag');
          setPayload(body);
          store.set(CACHE_KEY, JSON.stringify({ token, etag: etag.current, payload: body }));
        } else if (r.status !== 304) {
          throw new Error(String(r.status));
        }
        lastOk.current = Date.now();
        delay = POLL_MS;
      } catch {
        delay = Math.min(delay * 2, MAX_BACKOFF_MS);
        if (Date.now() - lastOk.current > STALE_RELOAD_MS) safeReload();
      }
      if (!stop) timer = setTimeout(tick, delay);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [token, onUnpaired]);

  if (!payload) return <Message big="Loading the menu…" />;
  return <TvStage payload={payload} />;
}

function Pairing({ onPaired }) {
  const [code, setCode] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let stop = false;
    let timer = null;
    let secret = null;
    const begin = async () => {
      try {
        const r = await fetch('/api/tv/pair', { method: 'POST', cache: 'no-store' });
        if (!r.ok) throw new Error(String(r.status));
        const body = await r.json();
        secret = body.secret;
        setCode(body.code);
        setError('');
        timer = setTimeout(check, 3000);
      } catch {
        setError("Can't reach the internet. Trying again…");
        timer = setTimeout(begin, 10_000);
      }
    };
    const check = async () => {
      try {
        const r = await fetch('/api/tv/pair/status', {
          method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ secret }),
        });
        const body = await r.json();
        if (stop) return;
        if (body.status === 'paired') { onPaired(body.token); return; }
        if (body.status === 'expired') { begin(); return; }
      } catch { /* try again next round */ }
      if (!stop) timer = setTimeout(check, 3000);
    };
    begin();
    return () => { stop = true; clearTimeout(timer); };
  }, [onPaired]);

  const host = window.location.host;
  return (
    <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
      color: '#fff', fontFamily: 'Inter, system-ui, sans-serif', textAlign: 'center', padding: '4vmin', background: '#1F2A44' }}>
      <div style={{ fontSize: '3.4vmin', opacity: 0.8 }}>To show your menu on this screen, go to</div>
      <div style={{ fontSize: '4.6vmin', fontWeight: 700, marginTop: '1vmin' }}>{host}/app/screens</div>
      <div style={{ fontSize: '3.4vmin', opacity: 0.8, marginTop: '1vmin' }}>on your phone or computer and enter</div>
      <div aria-live="polite" style={{ fontSize: '17vmin', fontWeight: 700, letterSpacing: '0.12em', marginTop: '3vmin',
        fontVariantNumeric: 'tabular-nums', color: '#FFD9CC' }}>
        {code ? `${code.slice(0, 3)} ${code.slice(3)}` : '··· ···'}
      </div>
      <div style={{ fontSize: '2.4vmin', opacity: 0.6, marginTop: '3vmin' }}>
        {error || 'A new code appears every 15 minutes. This page updates by itself once it\'s paired.'}
      </div>
    </div>
  );
}

function Message({ big }) {
  return (
    <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
      color: '#fff', fontFamily: 'Inter, system-ui, sans-serif', fontSize: '4vmin', background: '#1F2A44' }}>{big}</div>
  );
}
