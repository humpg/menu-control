import { useEffect, useState } from 'react';
import Sheet from './Sheet';
import Switch from './Switch';
import { ProNote, usePlan } from './Pro';

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const blank = { name: '', description: '', is_hidden: false, timed: false, days: [], start_time: '', end_time: '', name_alt: '', description_alt: '' };

export default function SectionSheet({ open, section, onClose, onSave, onDelete, altLanguage = null }) {
  const [f, setF] = useState(blank);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  // Times set up while on Pro keep working on Free and can be switched off;
  // setting or changing them needs Pro.
  const { pro } = usePlan();
  const wasTimed = !!(section?.days?.length || section?.start_time || section?.end_time);

  useEffect(() => {
    if (!open) return;
    setF(section ? {
      name: section.name, description: section.description || '', is_hidden: section.is_hidden,
      timed: !!(section.days?.length || section.start_time || section.end_time),
      days: section.days || [], start_time: section.start_time || '', end_time: section.end_time || '',
      name_alt: section.name_alt || '', description_alt: section.description_alt || '',
    } : blank);
    setError('');
    setBusy(false);
  }, [open, section]);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await onSave({ name: f.name, description: f.description.trim() || null, is_hidden: f.is_hidden,
        days: f.timed && f.days.length ? f.days : null,
        start_time: f.timed ? f.start_time || null : null, end_time: f.timed ? f.end_time || null : null,
        ...(altLanguage ? { name_alt: f.name_alt.trim() || null, description_alt: f.description_alt.trim() || null } : {}) });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const count = section?.items?.length || 0;
  return (
    <Sheet open={open} onClose={onClose} title={section ? 'Edit section' : 'New section'}
      footer={<>
        {section && (
          <button type="button" className="btn btn-danger" disabled={busy}
            onClick={() => onDelete(section, count)}>Delete</button>
        )}
        <span className="flex-1" />
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button type="submit" form="section-form" className="btn btn-primary" disabled={busy || !f.name.trim()}>Save</button>
      </>}>
      <form id="section-form" onSubmit={save} className="space-y-4">
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Section name</span>
          <input className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} maxLength={60} required autoFocus={!section} />
        </label>
        <label className="block">
          <span className="block text-sm font-semibold mb-1">Note under the heading <span className="font-normal text-muted">(optional)</span></span>
          <input className="field" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} maxLength={200} />
        </label>
        {altLanguage && (
          <div className="rounded-xl border border-line p-3 space-y-2">
            <div className="text-sm font-semibold">In {altLanguage}</div>
            <input className="field" placeholder="Section name" value={f.name_alt} maxLength={60} onChange={(e) => setF({ ...f, name_alt: e.target.value })} />
            <input className="field" placeholder="Note under the heading (optional)" value={f.description_alt} maxLength={200} onChange={(e) => setF({ ...f, description_alt: e.target.value })} />
          </div>
        )}
        <div className="flex items-center gap-3 border border-line rounded-xl px-3 py-3">
          <div className="flex-1">
            <div className="font-semibold">Hidden</div>
            <div className="text-xs text-muted">The whole section stays off your in-store menus and website.</div>
          </div>
          <Switch checked={f.is_hidden} onChange={(v) => setF({ ...f, is_hidden: v })} label="Hidden" />
        </div>
        <div className="border border-line rounded-xl px-3 py-3 space-y-3">
          <div className="flex items-center gap-3">
            <div className="flex-1">
              <div className="font-semibold">Only at certain times</div>
              <div className="text-xs text-muted">A breakfast or lunch menu: shown on your screens and website only then, in your shop’s time zone.</div>
            </div>
            <Switch checked={f.timed} onChange={(v) => setF({ ...f, timed: v })} label="Only at certain times"
              disabled={!pro && !wasTimed} />
          </div>
          {!pro && <ProNote>{wasTimed ? 'Changing the times' : 'Showing a section only at certain times'}</ProNote>}
          {f.timed && (
            <>
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Days">
                {DAYS.map((d, i) => (
                  <button type="button" key={d} aria-pressed={f.days.includes(i)}
                    onClick={() => setF((x) => ({ ...x, days: x.days.includes(i) ? x.days.filter((d) => d !== i) : [...x.days, i] }))}
                    className={`px-2.5 py-1.5 rounded-lg text-sm font-semibold border ${f.days.includes(i) ? 'bg-ink text-white border-ink' : 'border-line text-ink-soft'}`}>{d}</button>
                ))}
              </div>
              <div className="text-xs text-muted -mt-1.5">No days picked means every day.</div>
              <div className="flex items-center gap-2">
                <label className="flex-1"><span className="block text-xs font-semibold mb-1">From</span>
                  <input type="time" className="field" value={f.start_time} onChange={(e) => setF({ ...f, start_time: e.target.value })} /></label>
                <label className="flex-1"><span className="block text-xs font-semibold mb-1">Until</span>
                  <input type="time" className="field" value={f.end_time} onChange={(e) => setF({ ...f, end_time: e.target.value })} /></label>
              </div>
            </>
          )}
        </div>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </form>
    </Sheet>
  );
}
