import { useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api, session } from '../lib/api';
import AuthCard from '../components/AuthCard';

export default function SignIn() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const { data: info } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo });
  const [form, setForm] = useState({ email: '', password: '' });
  const [error, setError] = useState(params.get('ended') ? 'Your session ended. Sign in again.' : '');
  const reset = params.get('reset') === '1';
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const out = await api.login(form);
      session.set(out.token);
      nav('/app', { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  // A shop's own copy (backend app/oneshop.py): before its first-run setup
  // there is nobody to sign in, and after it there is nothing to sign up for.
  if (info?.one_shop && info.needs_setup) return <Navigate to="/signup" replace />;

  return (
    <AuthCard title="Sign in"
      // Under the form: a way to sign up, where there is one. A shop's own
      // copy has none. A demo site (backend app/demo.py) takes no new shops
      // and says so. Nothing shows until the server has said which this is.
      footer={!info || info.one_shop ? null
        : info.demo ? <>This site is a demo, so it isn’t taking new shops. <Link to="/" className="underline">Back to the demo</Link></>
        : <>New here? <Link to="/signup" className="underline">Set up a menu</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Email</span>
          <input className="field" type="email" autoComplete="email" value={form.email} onChange={set('email')} required autoFocus />
        </label>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Password</span>
          <input className="field" type="password" autoComplete="current-password" value={form.password}
            onChange={set('password')} required />
        </label>
        {reset && !error && <p role="status" className="text-sm text-ok">Password changed. Sign in with the new one.</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="text-sm text-center"><Link to="/forgot-password" className="underline text-ink-soft">Forgot password?</Link></p>
      </form>
    </AuthCard>
  );
}
