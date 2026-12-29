import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import Switch from './Switch';
import { ProNote, usePlan } from './Pro';

// Shop-wide settings that aren't about the look: the name, the time zone
// (which breakfast and lunch sections and slide schedules run by), how
// sold-out items show, and whether calories show.
const ZONES = [
  ['America/New_York', 'Eastern'], ['America/Chicago', 'Central'], ['America/Denver', 'Mountain'],
  ['America/Phoenix', 'Arizona'], ['America/Los_Angeles', 'Pacific'], ['America/Anchorage', 'Alaska'],
  ['Pacific/Honolulu', 'Hawaii'], ['America/Puerto_Rico', 'Atlantic (Puerto Rico)'],
  ['Europe/London', 'London'], ['Europe/Paris', 'Central Europe'], ['Australia/Sydney', 'Sydney'],
];

export default function ShopSettings({ store }) {
  const qc = useQueryClient();
  const [name, setName] = useState(store.name);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');
  useEffect(() => setName(store.name), [store.name]);

  const save = async (fields, what) => {
    setError('');
    setSaved('');
    try {
      await api.updateStore(fields);
      qc.invalidateQueries({ queryKey: ['me'] });
      qc.invalidateQueries({ queryKey: ['menu'] });
      setSaved(what);
    } catch (e) { setError(e.message); }
  };
  const zones = ZONES.some(([z]) => z === store.timezone) ? ZONES : [[store.timezone, store.timezone], ...ZONES];

  return (
    <section className="bg-white border border-line rounded-card divide-y divide-line">
      <div className="px-4 py-3">
        <h2 className="font-bold">Shop settings</h2>
        {saved && <p role="status" className="text-sm text-ok">{saved} saved.</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </div>
      <form className="px-4 py-3 flex gap-2 items-end" onSubmit={(e) => { e.preventDefault(); if (name.trim() && name !== store.name) save({ name: name.trim() }, 'Name'); }}>
        <label className="flex-1"><span className="block text-sm font-semibold mb-1">Shop name</span>
          <input className="field" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} /></label>
        <button className="btn btn-ghost" disabled={!name.trim() || name === store.name}>Save</button>
      </form>
      <label className="block px-4 py-3">
        <span className="block text-sm font-semibold mb-1">Time zone</span>
        <select className="field" value={store.timezone} onChange={(e) => save({ timezone: e.target.value }, 'Time zone')}>
          {zones.map(([z, label]) => <option key={z} value={z}>{label}</option>)}
        </select>
        <span className="block text-xs text-muted mt-1">Breakfast and lunch sections, and slide schedules, follow this clock.</span>
      </label>
      <label className="block px-4 py-3">
        <span className="block text-sm font-semibold mb-1">Sold-out items</span>
        <select className="field" value={store.sold_out_display} onChange={(e) => save({ sold_out_display: e.target.value }, 'Sold-out setting')}>
          <option value="strike">Crossed out, so customers know it’s usually there</option>
          <option value="hide">Taken off the menus until they’re back</option>
        </select>
      </label>
      <AltLanguage value={store.alt_language || ''} onSave={(v) => save({ alt_language: v }, 'Second language')} />
      <div className="flex items-center gap-3 px-4 py-3">
        <div className="flex-1">
          <div className="font-semibold">Show calories</div>
          <div className="text-xs text-muted">On items that have them, on your screens and website.</div>
        </div>
        <Switch checked={store.show_calories !== false} onChange={(v) => save({ show_calories: v }, 'Calories')} label="Show calories" />
      </div>
    </section>
  );
}

function AltLanguage({ value, onSave }) {
  const { pro } = usePlan();
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <form className="px-4 py-3" onSubmit={(e) => { e.preventDefault(); onSave(v.trim()); }}>
      <span className="block text-sm font-semibold mb-1">A second language <span className="font-normal text-muted">(optional)</span></span>
      <div className="flex gap-2">
        <input className="field flex-1" placeholder="Español" value={v} maxLength={24} onChange={(e) => setV(e.target.value)}
          aria-label="Second language" disabled={!pro} />
        {pro ? <button className="btn btn-ghost" disabled={v.trim() === value}>Save</button>
          : value && <button type="button" className="btn btn-ghost" onClick={() => onSave('')}>Turn off</button>}
      </div>
      {!pro && <ProNote className="mt-2">{value ? 'Changing the second language' : 'A second language'}</ProNote>}
      <span className="block text-xs text-muted mt-1">
        Its name as customers should see it. Then each item and section gets a place for it, your website gets a language
        switch, and each screen can show either language or both. Leave empty for one language.
      </span>
    </form>
  );
}
