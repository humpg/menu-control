import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, session } from '../lib/api';
import AuthCard from '../components/AuthCard';


export default function SignUp() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: templates = [] } = useQuery({ queryKey: ['templates'], queryFn: api.templates });
  const { data: info, isLoading: asking } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo });
  const [form, setForm] = useState({ store_name: '', email: '', password: '', template: 'ice_cream', signup_code: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const out = await api.signup(form);
      session.set(out.token);
      nav('/app', { replace: true });
      qc.setQueryData(['site-info'], (i) => (i ? { ...i, needs_setup: false } : i));
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  // A shop's own copy (backend app/oneshop.py): this page is its first-run
  // setup, shown once. After that there is nothing to sign up for.
  const own = !!info?.one_shop;
  if (own && !info.needs_setup) return <Navigate to={session.get() ? '/app' : '/login'} replace />;

  // A demo site (backend app/demo.py) takes no new shops, so this address
  // goes back to the demo. The form waits for the server's answer first, so
  // a demo site never shows it, even for a moment.
  if (asking) return null;
  if (info?.demo) return <Navigate to="/" replace />;

  return (
    <AuthCard title={own ? 'Set up your shop' : 'Set up your menu'}
      footer={own ? null : <>Already have an account? <Link to="/login" className="underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {own && (
          <p className="text-sm text-ink-soft">
            This is the first time this menu board has been opened. Whoever fills this in becomes its owner,
            and can invite the rest of the team afterwards.
          </p>
        )}
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Shop name</span>
          <input className="field" value={form.store_name} onChange={set('store_name')} required maxLength={80} autoFocus />
        </label>
        <fieldset>
          <legend className="text-sm font-semibold mb-2">Start from</legend>
          <div className="grid grid-cols-2 gap-2">
            {templates.map((t) => (
              <label key={t.key}
                className={`rounded-xl border p-3 cursor-pointer ${form.template === t.key ? 'border-ink ring-2 ring-ink/15 bg-white' : 'border-line bg-white/60'}`}>
                <input type="radio" name="template" value={t.key} checked={form.template === t.key}
                  onChange={set('template')} className="sr-only" />
                <span className="block font-semibold">{t.label}</span>
                <span className="block text-xs text-muted mt-0.5">{t.blurb}</span>
              </label>
            ))}
          </div>
          <p className="text-xs text-muted mt-2">You can change or delete every sample item afterwards.</p>
        </fieldset>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Email</span>
          <input className="field" type="email" autoComplete="email" value={form.email} onChange={set('email')} required />
        </label>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Password</span>
          <input className="field" type="password" autoComplete="new-password" minLength={10} value={form.password}
            onChange={set('password')} required />
          <span className="block text-xs text-muted mt-1">At least 10 characters.</span>
        </label>
        {info?.signup_code_required && (
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Sign-up code</span>
            <input className="field" value={form.signup_code} onChange={set('signup_code')} required autoComplete="off" />
            <span className="block text-xs text-muted mt-1">Sign-up is by invitation while we get started.</span>
          </label>
        )}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Setting up…' : 'Create my menu'}</button>
        {!own && (
          <p className="text-xs text-muted text-center">
            By creating an account you agree to the <Link to="/terms" className="underline">terms</Link> and
            the <Link to="/privacy" className="underline">privacy policy</Link>.
          </p>
        )}
      </form>
    </AuthCard>
  );
}
