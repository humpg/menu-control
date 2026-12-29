// A big, thumb-sized on/off switch. `tone` colors the "on" state.
export default function Switch({ checked, onChange, label, tone = 'ink', disabled = false }) {
  const on = { ink: 'bg-ink', warn: 'bg-warn', ok: 'bg-ok' }[tone];
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      onClick={(e) => { e.stopPropagation(); onChange(!checked); }}
      className={`relative inline-flex h-8 w-14 shrink-0 items-center rounded-full transition-colors ${checked ? on : 'bg-line'} disabled:opacity-50`}>
      <span className={`inline-block h-6 w-6 rounded-full bg-white shadow transition-transform ${checked ? 'translate-x-7' : 'translate-x-1'}`} />
    </button>
  );
}
