import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { ProNote, usePlan } from './Pro';

// A brand's locations: one menu, and at each location its own sold-out,
// coming-soon and hidden marks, prices if wanted, screens, website menu
// and staff phones (backend app/locations.py).
export default function LocationsCard() {
  const qc = useQueryClient();
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.locations });
  const [name, setName] = useState('');
  const [editing, setEditing] = useState(null);   // {id, name}
  const [error, setError] = useState('');
  const { pro } = usePlan();
  const refresh = () => { ['locations', 'screens', 'billing'].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); };

  const add = async (e) => {
    e.preventDefault();
    setError('');
    try { await api.addLocation(name.trim()); setName(''); refresh(); } catch (err) { setError(err.message); }
  };
  const rename = async (e) => {
    e.preventDefault();
    try { await api.renameLocation(editing.id, editing.name.trim()); setEditing(null); refresh(); } catch (err) { setError(err.message); }
  };
  const remove = async (l) => {
    if (!window.confirm(`Remove ${l.name}? Its screens and staff phones move to your main location, and its own sold-out marks and prices are dropped.`)) return;
    try { await api.removeLocation(l.id); refresh(); } catch (err) { setError(err.message); }
  };

  return (
    <section className="bg-white border border-line rounded-card p-4 space-y-3">
      <div>
        <h2 className="font-bold">Locations</h2>
        <p className="text-sm text-ink-soft">
          More than one shop? They share this menu. Each location keeps its own sold-out marks, prices if you want,
          screens, website menu and staff phones.
        </p>
      </div>
      <ul className="divide-y divide-line border border-line rounded-xl">
        {locations.map((l) => (
          <li key={l.id} className="px-3 py-2.5">
            {editing?.id === l.id ? (
              <form onSubmit={rename} className="flex gap-2">
                <input className="field flex-1" value={editing.name} maxLength={60} autoFocus onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
                <button className="btn btn-ghost" disabled={!editing.name.trim()}>Save</button>
              </form>
            ) : (
              <div className="flex items-center gap-3">
                <div className="flex-1 min-w-0">
                  <div className="font-semibold truncate">{l.name}{l.is_primary && <span className="text-muted font-normal"> · main</span>}</div>
                  <div className="text-xs text-muted font-mono">Website menu id {l.public_id}</div>
                </div>
                <button type="button" className="text-sm underline text-ink-soft" onClick={() => setEditing({ id: l.id, name: l.name })}>Rename</button>
                {!l.is_primary && <button type="button" className="text-sm underline text-red-700" onClick={() => remove(l)}>Remove</button>}
              </div>
            )}
          </li>
        ))}
      </ul>
      {pro ? (
        <form onSubmit={add} className="flex gap-2">
          <input className="field flex-1" placeholder="Another location, like Downtown" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
          <button className="btn btn-ghost" disabled={!name.trim()}>Add</button>
        </form>
      ) : <ProNote>Adding a location</ProNote>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </section>
  );
}
