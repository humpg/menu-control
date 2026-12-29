import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';

// Connecting Square: sign in to Square, pick the location this menu
// follows, and from then on Square's items, prices and sold-out marks
// flow in by themselves (backend app/square.py).
const ERRORS = {
  expired: 'That took too long, or the link was used already. Try connecting again.',
  declined: 'Square wasn’t connected: access wasn’t allowed.',
  square: 'Square didn’t accept the connection. Try again in a moment.',
};

function ago(iso) {
  if (!iso) return 'not yet';
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h} h ago` : new Date(iso).toLocaleDateString();
}

export default function SquareSetup() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const { data: st, isLoading } = useQuery({ queryKey: ['square'], queryFn: api.squareStatus, refetchInterval: 30_000 });
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  const owner = me?.user?.role !== 'manager';
  const [error, setError] = useState(ERRORS[params.get('error')] || '');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ['square'] }); qc.invalidateQueries({ queryKey: ['menu'] }); };

  const connect = async () => {
    setBusy(true);
    setError('');
    try { window.location.assign((await api.squareConnect()).url); } catch (e) { setError(e.message); setBusy(false); }
  };
  const syncNow = async () => {
    setBusy(true);
    setError('');
    try { setResult(await api.squareSync()); refresh(); } catch (e) { setError(e.message); }
    setBusy(false);
  };
  const disconnect = async () => {
    if (!window.confirm('Disconnect Square? Its items stay on your menu as ordinary items you can edit, and stop updating from Square.')) return;
    await api.squareDisconnect();
    setResult(null);
    refresh();
  };

  if (isLoading || !st) return <p className="text-muted">Loading…</p>;
  return (
    <div className="space-y-5">
      <div>
        <Link to="/app" className="text-sm text-ink-soft underline">← Menu</Link>
        <h1 className="text-2xl font-bold mt-2">Square</h1>
        <p className="text-sm text-muted mt-1">
          Already keep your items in Square? Connect it, and your menu follows Square by itself: new items, prices and
          anything marked sold out in Square show up on your in-store menus and website within a few minutes.
        </p>
      </div>

      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}

      {!st.available ? (
        <section className="bg-white border border-line rounded-card p-4">
          <p>The Square connection isn’t switched on yet.</p>
        </section>
      ) : !st.connected ? (
        <section className="bg-white border border-line rounded-card p-4 space-y-3">
          <h2 className="font-bold">Connect your Square account</h2>
          <ul className="text-sm text-ink-soft list-disc pl-5 space-y-1">
            <li>Menu Control only <strong>reads</strong> your Square items. It never changes anything in Square.</li>
            <li>You’ll sign in on Square’s own page, then come back here to pick which location this menu follows.</li>
          </ul>
          {owner ? <button type="button" className="btn btn-primary" onClick={connect} disabled={busy}>Connect Square</button>
            : <p className="text-sm text-muted">Only the shop’s owner can connect Square.</p>}
          {st.environment === 'sandbox' && <p className="text-xs text-muted">Test mode: this connects to a Square sandbox account, not a real one.</p>}
        </section>
      ) : !st.location_id ? (
        <PickLocation merchant={st.merchant_name} onDone={(r) => { setResult(r); refresh(); }} onError={setError} />
      ) : (
        <section className="bg-white border border-line rounded-card p-4 space-y-3">
          <div className="flex items-start gap-3">
            <span aria-hidden className={`mt-1.5 inline-block w-2.5 h-2.5 rounded-full ${st.needs_reconnect ? 'bg-warn' : 'bg-ok'}`} />
            <div className="flex-1 min-w-0">
              <h2 className="font-bold">In step with Square</h2>
              <p className="text-sm text-ink-soft">
                {st.merchant_name || 'Your Square account'} · {st.location_name} · {st.linked_items} item{st.linked_items === 1 ? '' : 's'} from Square
              </p>
              <p className="text-xs text-muted">Last updated {ago(st.last_synced_at)}. It checks every few minutes, and straight away when Square tells it something changed.</p>
            </div>
          </div>
          {st.needs_reconnect && (
            <div className="rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
              Square stopped accepting Menu Control’s sign-in. <button type="button" className="underline font-semibold" onClick={connect}>Connect again</button>
            </div>
          )}
          {st.last_error && !st.needs_reconnect && <p className="text-sm text-red-700">Last attempt: {st.last_error}</p>}
          {result && <p className="text-sm text-ok" role="status">Done: {result.added} added, {result.updated} updated, {result.removed} removed.</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" onClick={syncNow} disabled={busy}>{busy ? 'Updating…' : 'Update now'}</button>
            {owner && <button type="button" className="btn btn-danger" onClick={disconnect}>Disconnect</button>}
          </div>
        </section>
      )}

      <section className="bg-white border border-line rounded-card p-4 text-sm space-y-2">
        <h2 className="font-bold text-base">What comes from Square, and what stays yours</h2>
        <ul className="list-disc pl-5 space-y-1 text-ink-soft">
          <li><strong>From Square:</strong> item names, descriptions, prices (one per size), and sold-out marks for the chosen location. Change these in Square.</li>
          <li><strong>Allergens from Square too:</strong> the ingredients you list on a food and drink item in Square (milk, eggs, tree nuts…) show as allergens on your menus. Square has no coconut or color dyes, so add those as custom ingredients in Square (“Coconut”, “Red 40”), or tick them here.</li>
          <li><strong>Yours in Menu Control:</strong> tags, any allergens you tick, featured, hidden, the order things appear in, and anything you add that isn’t in Square.</li>
          <li><strong>One way only:</strong> Square doesn’t let other apps mark items sold out, so a sold-out tap in Menu Control shows on your screens and website but doesn’t change Square.</li>
          <li>Square categories become sections the first time. After that, move items between sections freely.</li>
        </ul>
      </section>
    </div>
  );
}

function PickLocation({ merchant, onDone, onError }) {
  const { data: locations, isLoading } = useQuery({ queryKey: ['square-locations'], queryFn: api.squareLocations });
  const [loc, setLoc] = useState('');
  const [mode, setMode] = useState('add');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (locations?.length && !loc) setLoc(locations.find((l) => l.active)?.id || locations[0].id); }, [locations, loc]);

  const go = async () => {
    if (mode === 'replace' && !window.confirm('Replace your current menu with your Square items? Sections and items you made in Menu Control are deleted.')) return;
    setBusy(true);
    onError('');
    try { onDone(await api.squarePickLocation(loc, mode)); } catch (e) { onError(e.message); setBusy(false); }
  };

  return (
    <section className="bg-white border border-line rounded-card p-4 space-y-4">
      <div>
        <h2 className="font-bold">Connected{merchant ? ` to ${merchant}` : ''}</h2>
        <p className="text-sm text-ink-soft">Pick the location whose items and sold-out marks this menu should follow.</p>
      </div>
      {isLoading ? <p className="text-muted">Loading locations…</p> : (
        <div className="space-y-1.5">
          {(locations || []).map((l) => (
            <label key={l.id} className="flex items-center gap-2">
              <input type="radio" name="loc" checked={loc === l.id} onChange={() => setLoc(l.id)} />
              <span>{l.name}{l.address && <span className="text-muted text-sm"> · {l.address}</span>}{!l.active && <span className="text-muted text-sm"> (inactive)</span>}</span>
            </label>
          ))}
        </div>
      )}
      <fieldset className="space-y-1.5">
        <legend className="text-sm font-semibold mb-1">Your current menu</legend>
        <label className="flex items-start gap-2">
          <input type="radio" name="mode" checked={mode === 'add'} onChange={() => setMode('add')} className="mt-1" />
          <span><strong>Keep it</strong> and add the Square items as new sections.</span>
        </label>
        <label className="flex items-start gap-2">
          <input type="radio" name="mode" checked={mode === 'replace'} onChange={() => setMode('replace')} className="mt-1" />
          <span><strong>Replace it</strong> with the Square items (good if you started from a sample menu).</span>
        </label>
      </fieldset>
      <button type="button" className="btn btn-primary" onClick={go} disabled={busy || !loc}>{busy ? 'Bringing items in…' : 'Bring in my Square items'}</button>
    </section>
  );
}
