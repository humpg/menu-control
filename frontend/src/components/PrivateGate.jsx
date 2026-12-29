import { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { request, session } from '../lib/api';
import AuthCard from './AuthCard';

// While the site is private (backend app/access.py, SITE_ACCESS_CODE), the
// pages that describe the product ask for the access code first. This is
// only the door: the server also refuses those pages' files without the
// cookie the code sets, so a page wrapped in this must be listed in
// access.py's PROTECTED too. The door says nothing about what the product
// is. A shop that is signed in is let through without the code.
//
// It is also where a shop's own copy (backend app/oneshop.py) turns away
// from these pages: they describe a hosted product, so that copy goes to
// its first-run setup or its sign-in instead.
export default function PrivateGate({ children }) {
  const [state, setState] = useState('checking');   // checking | locked | open | failed | oneshop
  const [home, setHome] = useState('/login');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const check = async () => {
    setState('checking');
    try {
      const res = await fetch('/api/site-info');
      if (!res.ok) throw new Error();
      const info = await res.json();
      if (info.one_shop) {
        setHome(info.needs_setup ? '/signup' : session.get() ? '/app' : '/login');
        setState('oneshop');
        return;
      }
      if (!info.locked) { setState('open'); return; }
      if (session.get()) {
        try { await request('POST', '/api/site-access', {}); setState('open'); return; } catch { /* ask for the code */ }
      }
      setState('locked');
    } catch { setState('failed'); }
  };
  useEffect(() => { check(); }, []);
  useEffect(() => { if (state === 'locked') document.title = 'Menu Control'; }, [state]);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await request('POST', '/api/site-access', { code });
      setState('open');
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  };

  if (state === 'open') return children;
  if (state === 'oneshop') return <Navigate to={home} replace />;
  if (state === 'checking') return null;
  if (state === 'failed') {
    return (
      <AuthCard title="Couldn’t load this page">
        <p className="text-ink-soft mb-4">Check your connection and try again.</p>
        <button type="button" className="btn btn-primary w-full" onClick={check}>Try again</button>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="This site is private" footer={<>Already have an account? <Link to="/login" className="underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-ink-soft">Enter the access code you were given.</p>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Access code</span>
          <input className="field" type="password" autoComplete="off" value={code}
            onChange={(e) => setCode(e.target.value)} required autoFocus />
        </label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Checking…' : 'Continue'}</button>
      </form>
    </AuthCard>
  );
}
