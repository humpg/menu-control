import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import StaffScreen from '../components/StaffScreen';

// What a team member sees after scanning the staff QR code: a PIN pad,
// then every item with a big Sold out switch and a Featured star, with a
// short how-to the first time (components/StaffScreen.jsx). That's all it
// can do (backend routers/staff.py). The unlocked session is kept
// per staff link, so a phone used for two shops keeps both.
const keyFor = (link) => `mb_staff_${link}`;
const keep = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode: unlock each visit */ } },
  del: (k) => { try { localStorage.removeItem(k); } catch { /* ignore */ } },
};

async function call(method, path, token, body) {
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers['Content-Type'] = 'application/json';
  const r = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined, cache: 'no-store' });
  let data = null;
  try { data = await r.json(); } catch { /* empty */ }
  if (!r.ok) { const e = new Error(typeof data?.detail === 'string' ? data.detail : 'Something went wrong.'); e.status = r.status; throw e; }
  return data;
}

export default function StaffPhone() {
  const { link } = useParams();
  const [token, setToken] = useState(() => keep.get(keyFor(link)));
  const [shop, setShop] = useState('');
  const [gone, setGone] = useState('');

  useEffect(() => {
    document.title = 'Staff controls';
    call('GET', `/api/staff/${encodeURIComponent(link)}`).then((d) => { setShop(d.store_name); document.title = `${d.store_name} · Staff controls`; })
      .catch((e) => setGone(e.message));
  }, [link]);

  const signOut = useCallback(() => { keep.del(keyFor(link)); setToken(null); }, [link]);

  if (gone) return <Center><p className="text-lg">{gone}</p></Center>;
  if (!token) return <PinPad link={link} shop={shop} onUnlocked={(t) => { keep.set(keyFor(link), t); setToken(t); }} />;
  return <Controls token={token} shop={shop} onExpired={signOut} />;
}

function Center({ children }) {
  return <div className="min-h-dvh flex flex-col items-center justify-center px-6 text-center">{children}</div>;
}

function PinPad({ link, shop, onUnlocked }) {
  const [pin, setPin] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (value) => {
    setBusy(true);
    setError('');
    try {
      const out = await call('POST', `/api/staff/${encodeURIComponent(link)}/unlock`, null, { pin: value });
      onUnlocked(out.token);
    } catch (e) {
      setError(e.message);
      setPin('');
      setBusy(false);
    }
  };
  const press = (d) => { if (pin.length < 8) setPin(pin + d); };
  return (
    <Center>
      <div className="text-sm text-muted">{shop || ' '}</div>
      <h1 className="text-2xl font-bold mt-1">Enter the staff PIN</h1>
      <div className="mt-5 h-10 text-3xl tracking-[0.4em] font-bold" aria-live="polite">{'•'.repeat(pin.length) || ' '}</div>
      <div className="h-6 text-sm text-red-700" role="alert">{error}</div>
      <div className="grid grid-cols-3 gap-3 mt-2 w-full max-w-xs">
        {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => <Key key={d} onClick={() => press(d)} disabled={busy}>{d}</Key>)}
        <Key onClick={() => setPin(pin.slice(0, -1))} disabled={busy} label="Delete">⌫</Key>
        <Key onClick={() => press('0')} disabled={busy}>0</Key>
        <Key onClick={() => submit(pin)} disabled={busy || pin.length < 4} label="Unlock" primary>→</Key>
      </div>
    </Center>
  );
}

function Key({ children, onClick, disabled, label, primary }) {
  return (
    <button type="button" onClick={onClick} disabled={disabled} aria-label={label}
      className={`h-16 rounded-2xl text-2xl font-bold border ${primary ? 'bg-ink text-white border-ink disabled:opacity-40' : 'bg-white border-line'} active:scale-95 transition-transform`}>
      {children}
    </button>
  );
}

function Controls({ token, shop, onExpired }) {
  const [menu, setMenu] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try { setMenu(await call('GET', '/api/staff-menu', token)); setError(''); }
    catch (e) { if (e.status === 401) onExpired(); else setError("Can't reach the menu. Check the Wi-Fi."); }
  }, [token, onExpired]);

  useEffect(() => {
    load();
    const t = setInterval(load, 15_000);   // so two phones on one shift agree
    return () => clearInterval(t);
  }, [load]);

  const change = async (item, fields) => {
    setMenu((m) => ({ ...m, sections: m.sections.map((s) => ({ ...s, items: s.items.map((i) => (i.id === item.id ? { ...i, ...fields } : i)) })) }));
    const body = 'status' in fields ? { status: fields.status } : { is_featured: fields.is_featured };
    try { await call('PATCH', `/api/staff-items/${item.id}`, token, body); }
    catch (e) { if (e.status === 401) onExpired(); else { setError("That didn't save. Try again."); load(); } }
  };

  const add = async (section, fields) => {
    let item;
    try { item = await call('POST', '/api/staff-items', token, { section_id: section.id, ...fields }); }
    catch (e) {
      if (e.status === 401) { onExpired(); return; }
      throw new Error(e.status === 403 ? 'Adding items is turned off. Ask the owner.' : e.message || "That didn't save. Try again.");
    }
    setMenu((m) => ({ ...m, sections: m.sections.map((s) => (s.id === section.id ? { ...s, items: [...s.items, item] } : s)) }));
  };

  const moveTo = async (locationId) => {
    try { await call('POST', '/api/staff-location', token, { location_id: locationId }); await load(); }
    catch (e) { if (e.status === 401) onExpired(); else setError("Couldn't switch locations. Try again."); }
  };

  return <StaffScreen menu={menu} shopName={shop} onChange={change} onAdd={add} onLocation={moveTo} onLock={onExpired} error={error} />;
}
