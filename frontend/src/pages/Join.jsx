import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, session } from '../lib/api';
import AuthCard from '../components/AuthCard';

// Joining a shop's team from an invite link (backend routers/team.py).
export default function Join() {
  const { token } = useParams();
  const nav = useNavigate();
  const [info, setInfo] = useState(null);
  const [gone, setGone] = useState('');
  const [form, setForm] = useState({ email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.joinInfo(token).then(setInfo).catch((e) => setGone(e.message)); }, [token]);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const out = await api.join(token, form);
      session.set(out.token);
      nav('/app', { replace: true });
    } catch (err) { setError(err.message); setBusy(false); }
  };

  if (gone) return <AuthCard title="This invite can’t be used"><p className="text-sm text-ink-soft">{gone}</p></AuthCard>;
  if (!info) return <AuthCard title="Joining…"><p className="text-sm text-muted">One moment.</p></AuthCard>;
  return (
    <AuthCard title={`Join ${info.store_name}`}>
      <p className="text-sm text-ink-soft mb-4">You’ve been invited to help run {info.store_name}’s menus as a manager. Choose how you’ll sign in.</p>
      <form onSubmit={submit} className="space-y-4">
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Your email</span>
          <input className="field" type="email" autoComplete="email" value={form.email} onChange={set('email')} required autoFocus />
        </label>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">A password</span>
          <input className="field" type="password" autoComplete="new-password" minLength={10} value={form.password} onChange={set('password')} required />
          <span className="block text-xs text-muted mt-1">At least 10 characters.</span>
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Joining…' : 'Join the team'}</button>
      </form>
    </AuthCard>
  );
}
