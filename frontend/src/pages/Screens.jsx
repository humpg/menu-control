import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { ProNote, usePlan } from '../components/Pro';

export function seenText(screen) {
  if (screen.online) return 'Showing now';
  if (!screen.last_seen_at) return 'Not connected yet';
  const mins = Math.round((Date.now() - new Date(screen.last_seen_at).getTime()) / 60000);
  if (mins < 60) return `Last seen ${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 48) return `Last seen ${hours} h ago`;
  return `Last seen ${new Date(screen.last_seen_at).toLocaleDateString()}`;
}

export function StatusDot({ online }) {
  return <span aria-hidden className={`inline-block w-2.5 h-2.5 rounded-full ${online ? 'bg-ok' : 'bg-line'}`} />;
}

export default function Screens() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data: screens = [], isLoading } = useQuery({ queryKey: ['screens'], queryFn: api.screens, refetchInterval: 20_000 });
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { pro, plan } = usePlan();
  const full = !pro && screens.length >= (plan?.free_screens ?? 2);

  const pair = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const screen = await api.pairScreen(code, name || 'Screen');
      qc.invalidateQueries({ queryKey: ['screens'] });
      qc.invalidateQueries({ queryKey: ['billing'] });
      nav(`/app/screens/${screen.id}`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div>
      <h1 className="text-2xl font-bold">Menu screens</h1>
      <p className="text-sm text-muted mt-1">The screens in your shop that show your menu. Any TV, monitor or projector with a web browser works, or one with a Fire TV Stick, a Chromecast with Google TV or a computer plugged in.</p>

      <form onSubmit={pair} className="bg-white border border-line rounded-card p-4 mt-5">
        <h2 className="font-bold text-lg">Add a screen</h2>
        <ol className="text-sm text-ink-soft mt-2 space-y-1 list-decimal pl-5">
          <li>On the screen, open the web browser and go to <strong className="text-ink">{window.location.host}/tv</strong></li>
          <li>It shows a six-letter code. Type it here.</li>
        </ol>
        {full ? <ProNote className="mt-3">A screen beyond the first {plan?.free_screens ?? 2}</ProNote> : (
        <div className="grid sm:grid-cols-[1fr_1fr_auto] gap-2 mt-3">
          <input className="field uppercase tracking-[0.2em] font-bold" placeholder="CODE" value={code} maxLength={9}
            onChange={(e) => setCode(e.target.value)} aria-label="Code shown on the screen" required autoComplete="off" />
          <input className="field" placeholder="Name, e.g. Front counter" value={name} maxLength={60}
            onChange={(e) => setName(e.target.value)} aria-label="Name for this screen" />
          <button className="btn btn-primary" disabled={busy || code.replace(/\W/g, '').length < 6}>Pair</button>
        </div>
        )}
        {error && <p role="alert" className="text-sm text-red-700 mt-2">{error}</p>}
      </form>

      <div className="mt-5 space-y-2">
        {isLoading && <p className="text-muted">Loading…</p>}
        {screens.map((s) => (
          <Link key={s.id} to={`/app/screens/${s.id}`}
            className="flex items-center gap-3 bg-white border border-line rounded-card px-4 py-3">
            <StatusDot online={s.online} />
            <div className="flex-1 min-w-0">
              <div className="font-semibold truncate">{s.name}</div>
              <div className="text-sm text-muted">{seenText(s)}</div>
            </div>
            <span className="text-sm text-ink-soft underline">Settings</span>
          </Link>
        ))}
        {!isLoading && screens.length === 0 && <p className="text-sm text-muted">No screens yet.</p>}
      </div>
    </div>
  );
}
