import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { ProNote, usePlan } from './Pro';

// The shop's team: the owner and managers. The owner invites a manager
// with a one-time link (good for 7 days) sent however they like; managers
// can do everything except the team, Square's sign-in, and exporting or
// deleting the shop.
export default function TeamCard({ me }) {
  const qc = useQueryClient();
  const owner = me.user.role === 'owner';
  const { pro } = usePlan();
  const { data } = useQuery({ queryKey: ['team'], queryFn: api.team });
  const [link, setLink] = useState('');
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: ['team'] });

  const invite = async () => {
    setError('');
    try {
      const r = await api.createInvite();
      setLink(`${window.location.origin}/join/${r.token}`);
      setCopied(false);
      refresh();
    } catch (e) { setError(e.message); }
  };
  const remove = async (m) => {
    if (!window.confirm(`Take ${m.email} off the team? They're signed out at once.`)) return;
    try { await api.removeMember(m.id); refresh(); } catch (e) { setError(e.message); }
  };
  const cancel = async (i) => { await api.cancelInvite(i.id); refresh(); };
  const copy = async () => { try { await navigator.clipboard.writeText(link); setCopied(true); } catch { /* select it instead */ } };

  return (
    <section className="bg-white border border-line rounded-card p-4 space-y-3">
      <div>
        <h2 className="font-bold">Team</h2>
        <p className="text-sm text-ink-soft">
          {owner
            ? 'Managers sign in with their own email and can run the menu, screens, website and staff phones. Only you can manage the team, connect Square, or download or delete the shop.'
            : 'You’re a manager. The owner manages the team, Square, and downloading or deleting the shop.'}
        </p>
      </div>
      <ul className="divide-y divide-line border border-line rounded-xl">
        {(data?.members || []).map((m) => (
          <li key={m.id} className="flex items-center gap-3 px-3 py-2.5">
            <div className="flex-1 min-w-0">
              <div className="font-semibold truncate">{m.email}{m.you && <span className="text-muted font-normal"> (you)</span>}</div>
              <div className="text-xs text-muted capitalize">{m.role}</div>
            </div>
            {owner && m.role !== 'owner' && <button type="button" className="text-sm underline text-red-700" onClick={() => remove(m)}>Remove</button>}
          </li>
        ))}
        {(data?.invites || []).map((i) => (
          <li key={`i${i.id}`} className="flex items-center gap-3 px-3 py-2.5">
            <div className="flex-1 min-w-0">
              <div className="font-semibold text-ink-soft">Invite waiting</div>
              <div className="text-xs text-muted">Manager · until {new Date(i.expires_at).toLocaleDateString()}</div>
            </div>
            <button type="button" className="text-sm underline text-ink-soft" onClick={() => cancel(i)}>Cancel</button>
          </li>
        ))}
      </ul>
      {owner && (
        link ? (
          <div className="rounded-xl bg-paper border border-line p-3 space-y-2">
            <div className="text-sm font-semibold">Send this link to your new manager</div>
            <div className="flex gap-2">
              <input className="field font-mono text-xs" readOnly value={link} onFocus={(e) => e.target.select()} aria-label="Invite link" />
              <button type="button" className="btn btn-ghost" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
            </div>
            <p className="text-xs text-muted">Works once, for 7 days. It’s shown only now; make another any time.</p>
          </div>
        ) : (
          pro ? <button type="button" className="btn btn-ghost" onClick={invite}>Invite a manager</button>
            : <ProNote>Inviting a manager</ProNote>
        )
      )}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}
