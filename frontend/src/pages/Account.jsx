import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, session } from '../lib/api';
import ShopSettings from '../components/ShopSettings';
import TeamCard from '../components/TeamCard';
import LocationsCard from '../components/LocationsCard';

// The owner's account: download everything, or delete the shop for good.
export default function Account() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  // What kind of site this is, for the links at the foot of the page.
  const { data: site } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo, staleTime: 5 * 60_000 });
  const [pw, setPw] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const download = async () => {
    const data = await api.exportAccount();
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `menu-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const remove = async (e) => {
    e.preventDefault();
    if (!window.confirm('Delete the shop, its menu, screens, pictures and staff link for good? This can’t be undone.')) return;
    setBusy(true);
    setError('');
    try {
      await api.deleteAccount(pw, name);
      session.clear();
      qc.clear();
      nav('/?deleted=1', { replace: true });
    } catch (err) { setError(err.message); setBusy(false); }
  };

  if (!me) return <p className="text-muted">Loading…</p>;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Account</h1>
        <p className="text-sm text-muted mt-1">Signed in as {me.user.email}.</p>
      </div>

      <ShopSettings store={me.store} />

      <TeamCard me={me} />

      <LocationsCard />

      {me.user.role === 'owner' && (<>
      <section className="bg-white border border-line rounded-card p-4 space-y-2">
        <h2 className="font-bold">Download your data</h2>
        <p className="text-sm text-ink-soft">Your menu, screens, slides and settings as one file, to keep or to move somewhere else.</p>
        <button type="button" className="btn btn-ghost" onClick={download}>Download</button>
      </section>

      <form onSubmit={remove} className="bg-white border border-red-200 rounded-card p-4 space-y-3">
        <h2 className="font-bold text-red-800">Delete this shop</h2>
        <p className="text-sm text-ink-soft">
          Removes the menu, every screen and slide, every picture, the staff link and this account. Screens go back to a pairing code
          and the website menu stops showing. Copies in our backups are gone within 14 days.
        </p>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Type the shop’s name: <strong>{me.store.name}</strong></span>
          <input className="field" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" required />
        </label>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Your password</span>
          <input className="field" type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="btn btn-danger" disabled={busy || name.trim() !== me.store.name || !pw}>Delete the shop for good</button>
      </form>
      </>)}

      {/* The hosted service's terms. A demo site and a shop's own copy have none, so no links there. */}
      {site && !site.demo && !site.one_shop && (
        <p className="text-sm text-muted"><Link to="/terms" className="underline">Terms</Link> · <Link to="/privacy" className="underline">Privacy</Link></p>
      )}
    </div>
  );
}
