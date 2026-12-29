import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import AuthCard from '../components/AuthCard';

// "Forgot password?" and the page its emailed link opens.
export function ForgotPassword() {
  const { data: mail } = useQuery({ queryKey: ['email-available'], queryFn: api.emailAvailable });
  const { data: site } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo });
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try { await api.forgotPassword(email); setSent(true); } catch (err) { setError(err.message); }
    setBusy(false);
  };

  return (
    <AuthCard title="Reset your password" footer={<Link to="/login" className="underline">Back to sign in</Link>}>
      {mail && !mail.available ? (
        site?.one_shop ? (
          <p>
            This menu board runs on your shop’s own device, so it can’t email you a link. Whoever looks after the
            device can make a reset link on it: the setup guide says how.
          </p>
        ) : (
          <p>Password reset by email isn’t switched on yet. Contact support and we’ll reset it for you.</p>
        )
      ) : sent ? (
        <p role="status">If there’s an account for <strong>{email}</strong>, we’ve sent it a link to choose a new password. It works for 30 minutes. Check your spam folder if it doesn’t arrive.</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Your account’s email</span>
            <input className="field" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
          </label>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Sending…' : 'Email me a link'}</button>
        </form>
      )}
    </AuthCard>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const token = params.get('token') || '';
  const [pw, setPw] = useState('');
  const [again, setAgain] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (pw !== again) { setError('The two passwords don’t match.'); return; }
    setBusy(true);
    setError('');
    try {
      await api.resetPassword(token, pw);
      nav('/login?reset=1', { replace: true });
    } catch (err) { setError(err.message); setBusy(false); }
  };

  return (
    <AuthCard title="Choose a new password" footer={<Link to="/forgot-password" className="underline">Ask for a new link</Link>}>
      {!token ? <p>This link is missing its code. Open the link from the email again.</p> : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block">
            <span className="block text-sm font-semibold mb-1">New password</span>
            <input className="field" type="password" autoComplete="new-password" minLength={10} value={pw} onChange={(e) => setPw(e.target.value)} required autoFocus />
            <span className="block text-xs text-muted mt-1">At least 10 characters. Every device signed in to this account will be signed out.</span>
          </label>
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Same again</span>
            <input className="field" type="password" autoComplete="new-password" minLength={10} value={again} onChange={(e) => setAgain(e.target.value)} required />
          </label>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Saving…' : 'Save new password'}</button>
        </form>
      )}
    </AuthCard>
  );
}
