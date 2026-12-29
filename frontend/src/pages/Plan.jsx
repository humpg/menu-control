import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { PRO_FEATURES, freeFeatures, priceLine } from '../lib/plans';
import { ProChip } from '../components/Pro';

// The shop's plan, and paying for Pro (backend app/billing.py). Stripe's
// own pages take the card, show the invoices and cancel; this page sends
// the owner there and back.
const day = (iso) => new Date(iso).toLocaleDateString([], { month: 'long', day: 'numeric' });
const money = (n) => `$${n}`;

export default function Plan() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const { data: p, isLoading } = useQuery({ queryKey: ['billing'], queryFn: api.billing });
  // Whether Square can be connected here, so the Free list only names it then.
  const { data: site } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo, staleTime: 5 * 60_000 });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const done = useRef(false);

  // Back from Stripe Checkout: take the subscription now, not when the
  // webhook gets here.
  useEffect(() => {
    const id = params.get('checkout');
    if (!id || done.current) return;
    done.current = true;
    api.billingCheckoutDone(id)
      .then(() => { setMsg('Welcome to Menu Control Pro. Thank you!'); qc.invalidateQueries({ queryKey: ['billing'] }); })
      .catch((e) => setError(e.message))
      .finally(() => setParams({}, { replace: true }));
  }, [params, qc, setParams]);

  const go = async (call) => {
    setBusy(true);
    setError('');
    try { window.location.assign((await call()).url); } catch (e) { setError(e.message); setBusy(false); }
  };

  if (isLoading || !p) return <p className="text-muted">Loading…</p>;
  const sub = p.subscription;
  const canBuy = p.available && p.owner && (p.why === 'trial' || p.why === 'free');
  const locs = `${p.locations} location${p.locations === 1 ? '' : 's'}`;

  return (
    <div className="space-y-5">
      <div>
        <Link to="/app/account" className="text-sm text-ink-soft underline">← Account</Link>
        <h1 className="text-2xl font-bold mt-2">Plan</h1>
      </div>

      {msg && <p role="status" className="text-sm text-ok">{msg}</p>}
      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}

      <section className="bg-white border border-line rounded-card p-4 space-y-3">
        <div className="flex items-center gap-2">
          <h2 className="font-bold text-lg">{p.plan === 'pro' ? 'Menu Control Pro' : 'Menu Control Free'}</h2>
          {p.plan === 'pro' && <ProChip />}
        </div>
        <Status p={p} sub={sub} locs={locs} />
        {sub?.past_due && (
          <p className="text-sm rounded-lg border border-warn/40 bg-warn/10 px-3 py-2">
            The last payment didn’t go through. Stripe will try the card again; update it to keep Pro.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {canBuy && (
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => go(api.billingCheckout)}>
              Get Pro · {money(p.price.monthly)}/month
            </button>
          )}
          {p.available && p.owner && sub && (
            <button type="button" className={`btn ${canBuy ? 'btn-ghost' : 'btn-primary'}`} disabled={busy} onClick={() => go(api.billingPortal)}>
              {sub.past_due ? 'Update your card' : 'Manage billing'}
            </button>
          )}
        </div>
        {canBuy && (
          <p className="text-xs text-muted">
            {priceLine(p.price)}, so {money(p.price.monthly)} for your {locs}.
            {p.why === 'trial' ? ' Subscribing now keeps your free days: the first charge is when the trial ends.' : ''}
            {' '}You pay on Stripe’s page; Menu Control never sees your card. Cancel any time.
          </p>
        )}
        {!p.owner && p.available && <p className="text-xs text-muted">Only the shop’s owner can change the plan.</p>}
      </section>

      <div className="grid sm:grid-cols-2 gap-4">
        <section className="bg-white border border-line rounded-card p-4">
          <h2 className="font-bold">Free</h2>
          <p className="text-sm text-muted mb-2">$0, for as long as you like.</p>
          <ul className="text-sm space-y-1.5 list-disc pl-5">{freeFeatures(!!site?.square_available).map((f) => <li key={f}>{f}</li>)}</ul>
        </section>
        <section className="bg-white border-2 border-ink rounded-card p-4">
          <h2 className="font-bold">Pro <ProChip className="ml-1" /></h2>
          <p className="text-sm text-muted mb-2">{priceLine(p.price)}.</p>
          <p className="text-sm font-semibold mb-1">Everything in Free, and:</p>
          <ul className="text-sm space-y-1.5 list-disc pl-5">{PRO_FEATURES.map((f) => <li key={f}>{f}</li>)}</ul>
        </section>
      </div>
      <p className="text-xs text-muted">
        If Pro ends, nothing goes blank: your screens, photos, slides and timed sections keep showing as they were. You
        can remove them any time, and adding or changing them needs Pro again.
      </p>
    </div>
  );
}

function Status({ p, sub, locs }) {
  if (p.why === 'billing_off') return <p className="text-sm text-ink-soft">Every shop has Pro while payments are being set up.</p>;
  if (p.why === 'comp') return <p className="text-sm text-ink-soft">Your shop has Pro at no charge.</p>;
  if (p.why === 'trial') {
    return (
      <p className="text-sm text-ink-soft">
        Free trial of Pro: <strong>{p.trial_days_left} day{p.trial_days_left === 1 ? '' : 's'} left</strong>, until{' '}
        {day(p.trial_ends_at)}. After that your shop moves to Free unless you subscribe.
      </p>
    );
  }
  if (p.why === 'subscribed') {
    const end = sub?.current_period_end && day(sub.current_period_end);
    return (
      <p className="text-sm text-ink-soft">
        {money(p.price.monthly)} a month for your {locs}.{' '}
        {end && (sub.cancel_at_period_end ? `Cancelled: Pro ends on ${end}.` : `Next payment on ${end}.`)}
      </p>
    );
  }
  return (
    <p className="text-sm text-ink-soft">
      Everything you need for one shop with up to {p.free_screens} screens. Pro adds more screens and locations, managers,
      photos and video, menus by time of day, a second language, offline alerts and posting to Instagram.
    </p>
  );
}
