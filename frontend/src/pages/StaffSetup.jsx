import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import QRCode from 'qrcode';
import { api } from '../lib/api';
import StaffScreen, { StaffGuide, statusFields } from '../components/StaffScreen';
import Switch from '../components/Switch';

// The owner's side of staff controls: turn the link on with a PIN, share it
// (a QR code to scan, or the link itself), see how many phones are using
// it, and change or turn it off — which signs every phone out.
export default function StaffSetup() {
  const qc = useQueryClient();
  const { data: link, isLoading } = useQuery({ queryKey: ['staff-link'], queryFn: api.staffLink });
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  const [pin, setPin] = useState('');
  const [shownPin, setShownPin] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [qr, setQr] = useState('');
  const url = link?.enabled ? `${window.location.origin}/staff/${link.token}` : '';

  useEffect(() => {
    if (!url) { setQr(''); return; }
    QRCode.toDataURL(url, { margin: 1, width: 360, errorCorrectionLevel: 'M' }).then(setQr).catch(() => setQr(''));
  }, [url]);

  const save = async (e) => {
    e.preventDefault();
    if (link?.enabled && !window.confirm('Every phone using the current link is signed out, and the old link stops working. Go ahead?')) return;
    setBusy(true);
    setError('');
    try {
      await api.setStaffLink(pin);
      setShownPin(pin);
      setPin('');
      qc.invalidateQueries({ queryKey: ['staff-link'] });
    } catch (err) { setError(err.message); }
    setBusy(false);
  };

  const turnOff = async () => {
    if (!window.confirm('Turn off staff controls? Every phone is signed out.')) return;
    await api.deleteStaffLink();
    setShownPin('');
    qc.invalidateQueries({ queryKey: ['staff-link'] });
  };

  if (isLoading) return <p className="text-muted">Loading…</p>;

  return (
    <div className="space-y-5">
      <div className="print:hidden">
        <h1 className="text-2xl font-bold">Staff</h1>
        <p className="text-sm text-muted mt-1">
          Let your team mark things sold out (and back) from their own phones, without an account.
          They can't change prices, names or anything else.
        </p>
      </div>

      {link?.enabled && (
        <section className="bg-white border border-line rounded-card p-4 space-y-3 print:hidden">
          <div className="flex flex-col sm:flex-row gap-4 items-start">
            {qr && <img src={qr} alt="QR code for the staff link" className="w-44 h-44 border border-line rounded-lg" />}
            <div className="flex-1 min-w-0 space-y-2">
              <h2 className="font-bold text-lg">Staff link is on</h2>
              <p className="text-sm text-ink-soft">Scan the code with a phone camera, or send the link. Then enter the PIN. {UNLOCK_NOTE[link.unlock] || UNLOCK_NOTE.pin}</p>
              <CopyField value={url} />
              <p className="text-sm text-muted">
                {link.phones === 0 ? 'No phones signed in right now.' : `${link.phones} phone${link.phones === 1 ? '' : 's'} signed in right now.`}
              </p>
              {shownPin && (
                <p className="text-sm bg-paper border border-line rounded-lg px-3 py-2">
                  PIN: <strong className="tracking-[0.2em] text-lg">{shownPin}</strong>
                  <span className="block text-xs text-muted">Shown only now. Write it down where the team can find it.</span>
                </p>
              )}
            </div>
          </div>
        </section>
      )}

      {link?.enabled && qr && (
        <button type="button" className="btn btn-ghost print:hidden" onClick={() => window.print()}>Print a sign for the team</button>
      )}

      <form onSubmit={save} className="bg-white border border-line rounded-card p-4 space-y-3 print:hidden">
        <h2 className="font-bold">{link?.enabled ? 'Change the PIN (and the link)' : 'Turn on staff controls'}</h2>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">{link?.enabled ? 'New PIN' : 'Choose a PIN'}</span>
          <input className="field tracking-[0.3em] font-bold max-w-48" inputMode="numeric" pattern="[0-9]{4,8}" minLength={4} maxLength={8}
            value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} required autoComplete="off" />
          <span className="block text-xs text-muted mt-1">4 to 8 digits. Change it when someone leaves the team.</span>
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-primary" disabled={busy || pin.length < 4}>{link?.enabled ? 'Change PIN and link' : 'Turn on'}</button>
          {link?.enabled && <button type="button" className="btn btn-danger" onClick={turnOff}>Turn off</button>}
        </div>
      </form>

      {link?.enabled && <AddingSetting value={!!link.can_add} />}
      {link?.enabled && <UnlockSetting value={link.unlock || 'pin'} />}

      <PhonePreview canAdd={!!link?.can_add} />

      {link?.enabled && qr && <PrintSign shop={me?.store?.name} qr={qr} url={url} />}
    </div>
  );
}

const UNLOCK_NOTE = {
  pin: 'A phone stays unlocked until you change the PIN.',
  '30d': 'A phone stays unlocked for 30 days.',
  '12h': 'A phone stays unlocked for one shift (12 hours).',
};

const UNLOCK_CHOICES = [
  ['pin', 'Until I change the PIN', 'Nobody has to sign in again. Change the PIN when someone leaves, and every phone is signed out.'],
  ['30d', 'For 30 days', 'Each phone asks for the PIN again once a month.'],
  ['12h', 'For one shift', 'Each phone asks for the PIN again after 12 hours.'],
];

// Whether staff phones may add items: a name, a price, allergens, and
// featured or coming soon. They still can't edit or delete anything.
function AddingSetting({ value }) {
  const qc = useQueryClient();
  const [error, setError] = useState('');
  const flip = async (v) => {
    setError('');
    qc.setQueryData(['staff-link'], (l) => (l ? { ...l, can_add: v } : l));
    try { await api.setStaffAdding(v); } catch (e) { setError(e.message); }
    qc.invalidateQueries({ queryKey: ['staff-link'] });
  };
  return (
    <section className="bg-white border border-line rounded-card p-4 print:hidden">
      <div className="flex items-start gap-3">
        <div className="flex-1">
          <h2 className="font-bold">Let the team add items</h2>
          <p className="text-sm text-muted mt-0.5">
            For today’s specials: an “Add” button on each section of their phones, for a name, a price and allergens.
            They still can’t change or delete anything you made.
          </p>
        </div>
        <Switch checked={value} onChange={flip} label="Let the team add items" />
      </div>
      {error && <p role="alert" className="text-sm text-red-700 mt-2">{error}</p>}
    </section>
  );
}

// How long a phone stays unlocked after the PIN. A shorter choice applies
// to phones already signed in, too.
function UnlockSetting({ value }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const choose = async (v) => {
    if (v === value) return;
    setBusy(true);
    setError('');
    try {
      await api.setStaffUnlock(v);
      qc.invalidateQueries({ queryKey: ['staff-link'] });
    } catch (e) { setError(e.message); }
    setBusy(false);
  };
  return (
    <fieldset className="bg-white border border-line rounded-card p-4 space-y-2 print:hidden" disabled={busy}>
      <legend className="font-bold float-left w-full mb-1">Phones stay unlocked</legend>
      {UNLOCK_CHOICES.map(([v, label, hint]) => (
        <label key={v} className="flex items-start gap-2">
          <input type="radio" name="unlock" className="mt-1" checked={value === v} onChange={() => choose(v)} />
          <span><strong>{label}</strong><span className="block text-sm text-muted">{hint}</span></span>
        </label>
      ))}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </fieldset>
  );
}

// What a team member's phone shows, working but not saving, beside the
// steps it walks them through.
function PhonePreview({ canAdd }) {
  const { data } = useQuery({ queryKey: ['menu'], queryFn: api.menu });
  const [menu, setMenu] = useState(null);
  useEffect(() => {
    if (data && !menu) setMenu({ store: { name: data.store.name }, sections: data.sections.map((s) => ({ id: s.id, name: s.name, items: s.items })) });
  }, [data, menu]);
  const change = (item, fields) => setMenu((m) => ({ ...m, sections: m.sections.map((s) => ({ ...s, items: s.items.map((i) => (i.id === item.id ? { ...i, ...fields } : i)) })) }));
  const add = (section, f) => setMenu((m) => ({ ...m, sections: m.sections.map((s) => (s.id !== section.id ? s : {
    ...s, items: [...s.items, { id: `try-${Date.now()}`, name: f.name, is_featured: f.is_featured, ...statusFields(f.status) }] })) }));
  return (
    <section className="print:hidden">
      <h2 className="font-bold text-lg">What your team sees</h2>
      <p className="text-sm text-muted mt-1">Try it: taps here don’t change your menu. The first time someone opens the link, the steps show above the list.</p>
      <div className="grid md:grid-cols-2 gap-5 mt-3 items-start">
        <div className="mx-auto w-full max-w-[340px] rounded-[2.2rem] border-[10px] border-[#111] bg-paper shadow-xl overflow-hidden">
          <div className="h-[560px] overflow-y-auto">
            {menu ? <StaffScreen menu={{ ...menu, store: { ...menu.store, color: data?.store?.theme?.primary } }} onChange={change} onAdd={add} canAdd={canAdd} preview />
              : <p className="p-4 text-muted">Loading…</p>}
          </div>
        </div>
        <StaffGuide canAdd={canAdd} />
      </div>
    </section>
  );
}

// A sheet to pin up in the back: the QR code and the steps. The PIN is
// left off on purpose; it's for the team to know, not the wall.
function PrintSign({ shop, qr, url }) {
  return (
    <div className="hidden print:block text-black">
      <div style={{ fontSize: 28, fontWeight: 700 }}>{shop}</div>
      <div style={{ fontSize: 40, fontWeight: 700, marginTop: 8 }}>Something sold out? Mark it from your phone.</div>
      <div style={{ display: 'flex', gap: 36, marginTop: 28, alignItems: 'flex-start' }}>
        <img src={qr} alt="" style={{ width: 260, height: 260 }} />
        <ol style={{ fontSize: 22, lineHeight: 1.5, paddingLeft: 24, listStyle: 'decimal' }}>
          <li>Point your phone’s camera at the code and open the link.</li>
          <li>Enter the staff PIN. Ask a manager if you don’t know it.</li>
          <li>Tap <strong>Available</strong> to mark something sold out. Tap again when it’s back.</li>
          <li>Tap the <strong>★</strong> to feature something on the in-store menus and the website.</li>
        </ol>
      </div>
      <div style={{ fontSize: 14, marginTop: 24, color: '#555' }}>{url}</div>
    </div>
  );
}

function CopyField({ value }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex gap-2">
      <input className="field font-mono text-xs" readOnly value={value} onFocus={(e) => e.target.select()} aria-label="Staff link" />
      <button type="button" className="btn btn-ghost" onClick={async () => {
        try { await navigator.clipboard.writeText(value); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* select by hand */ }
      }}>{copied ? 'Copied' : 'Copy'}</button>
    </div>
  );
}
