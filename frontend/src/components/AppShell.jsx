import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, session } from '../lib/api';

const TABS = [
  { to: '/app', label: 'Menu', end: true },
  { to: '/app/screens', label: 'Screens' },
  { to: '/app/website', label: 'Website' },
  { to: '/app/look', label: 'Look' },
  { to: '/app/staff', label: 'Staff' },
];

export default function AppShell() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  // A shop's own copy (backend app/oneshop.py) has no plans to choose, and
  // its menu can't be reached from outside the shop, so there is no
  // website menu to hand out.
  const { data: site } = useQuery({ queryKey: ['site-info'], queryFn: api.siteInfo, staleTime: 5 * 60_000 });
  const own = !!site?.one_shop;
  const tabs = own ? TABS.filter((t) => t.to !== '/app/website') : TABS;
  // The Menu page is wider on big screens, for the live screen previews.
  const width = useLocation().pathname === '/app' ? 'max-w-3xl lg:max-w-6xl' : 'max-w-3xl';

  const signOut = async () => {
    try { await api.logout(); } catch { /* already gone */ }
    session.clear();
    qc.clear();
    nav('/login', { replace: true });
  };

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-20 bg-paper/95 backdrop-blur border-b border-line print:hidden">
        {/* On a phone the tabs get a row of their own under the shop name;
            from tablet width up they share one row. */}
        <div className={`${width} mx-auto px-4 py-2 flex flex-wrap items-center gap-x-3 gap-y-1`}>
          <span className="font-bold truncate flex-1 min-w-0 order-1">{me?.store?.name || ' '}</span>
          <span className="flex gap-3 order-2 sm:order-3">
            {!own && <NavLink to="/app/plan" className="text-sm text-muted underline whitespace-nowrap">Plan</NavLink>}
            <NavLink to="/app/account" className="text-sm text-muted underline whitespace-nowrap">Account</NavLink>
            <button type="button" onClick={signOut} className="text-sm text-muted underline whitespace-nowrap">Sign out</button>
          </span>
          <nav className="flex gap-0.5 w-full sm:w-auto order-3 sm:order-2 overflow-x-auto">
            {tabs.map((t) => (
              <NavLink key={t.to} to={t.to} end={t.end}
                className={({ isActive }) => `px-2.5 sm:px-3 py-2 rounded-lg text-sm font-semibold whitespace-nowrap ${isActive ? 'bg-ink text-white' : 'text-ink-soft'}`}>
                {t.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <PlanBanner width={width} />
      <OfflineBanner width={width} />
      <main className={`${width} mx-auto px-4 py-5 pb-24`}>
        <Outlet />
      </main>
    </div>
  );
}

// The last days of the free trial, and a card that was declined.
function PlanBanner({ width }) {
  const { pathname } = useLocation();
  const { data: p } = useQuery({ queryKey: ['billing'], queryFn: api.billing, staleTime: 60_000 });
  if (!p || pathname === '/app/plan') return null;
  let text = null;
  if (p.subscription?.past_due) text = 'Your last Menu Control Pro payment didn’t go through. Update your card to keep Pro.';
  else if (p.why === 'trial' && p.trial_days_left <= 3) {
    text = `Your Pro trial ends in ${p.trial_days_left} day${p.trial_days_left === 1 ? '' : 's'}. After that your shop moves to Free.`;
  }
  if (!text) return null;
  return (
    <div role="status" className="bg-warn/10 border-b border-warn/30 print:hidden">
      <div className={`${width} mx-auto px-4 py-2 text-sm`}>
        {text} <NavLink to="/app/plan" className="underline font-semibold">See plans</NavLink>
      </div>
    </div>
  );
}

// A screen that stopped checking in (backend app/alerts.py marks it after
// ten minutes). Clears by itself when it comes back.
function OfflineBanner({ width }) {
  const { data: screens } = useQuery({ queryKey: ['screens'], queryFn: api.screens, refetchInterval: 60_000 });
  const down = (screens || []).filter((s) => s.offline_since);
  if (!down.length) return null;
  const at = (iso) => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  return (
    <div role="status" className="bg-warn/10 border-b border-warn/30 print:hidden">
      <div className={`${width} mx-auto px-4 py-2 text-sm`}>
        {down.map((s) => (
          <div key={s.id}>
            <strong>{s.name}</strong> has been offline since {at(s.offline_since)}. Check the TV is on and connected.{' '}
            <NavLink to={`/app/screens/${s.id}`} className="underline">Screen settings</NavLink>
          </div>
        ))}
      </div>
    </div>
  );
}
