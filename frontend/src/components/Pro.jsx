import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';

// The shop's plan (backend app/billing.py). While it loads, or with
// billing switched off, everything counts as Pro: the server has the last
// word anyway, and a lock that flashes up and disappears is worse.
export function usePlan() {
  const { data } = useQuery({ queryKey: ['billing'], queryFn: api.billing, staleTime: 60_000 });
  return { plan: data, pro: !data || data.plan === 'pro' };
}

export function ProChip({ className = '' }) {
  return (
    <span className={`inline-block align-middle rounded-full bg-brand/10 text-brand-deep text-[11px] font-bold uppercase tracking-wide px-1.5 py-0.5 ${className}`}>
      Pro
    </span>
  );
}

// "<thing> is part of Menu Control Pro. See plans", where a Pro control would be.
export function ProNote({ children, className = '' }) {
  return (
    <p className={`text-sm text-ink-soft rounded-lg bg-paper border border-line px-3 py-2 ${className}`}>
      <ProChip className="mr-1.5" />
      {children} {children ? 'is' : ''} part of Menu Control Pro.{' '}
      <Link to="/app/plan" className="underline font-semibold">See plans</Link>
    </p>
  );
}
