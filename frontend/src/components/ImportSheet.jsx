import { useEffect, useState } from 'react';
import Sheet from './Sheet';
import { api } from '../lib/api';

// Bring a menu in from a file: a spreadsheet saved as CSV, or a Menu Control JSON
// file. It checks the whole file first and shows what it found; nothing is
// written until the owner presses Import (backend app/menu_import.py).
const EXAMPLE = `section,name,description,prices,tags,allergens,sold_out,featured
Cones,Kiddie,,4.25,,,,
Cones,Double,,Cup 7.50; Waffle cone 8.95,,,,yes
Flavors,Vanilla,Our classic.,,,Milk; Eggs,,
Flavors,Raspberry Sorbet,,,Vegan,,,
`;

function downloadExample() {
  const url = URL.createObjectURL(new Blob([EXAMPLE], { type: 'text/csv' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: 'menu-example.csv' });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function ImportSheet({ open, onClose, onImported, hasMenu }) {
  const [file, setFile] = useState(null);       // {name, format, text}
  const [mode, setMode] = useState('add');
  const [check, setCheck] = useState(null);     // the dry run's answer
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setFile(null); setCheck(null); setError(''); setBusy(false); setMode('add');
  }, [open]);

  const pick = async (e) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (!f) return;
    setCheck(null);
    setError('');
    const format = /\.json$/i.test(f.name) ? 'json' : /\.(csv|txt)$/i.test(f.name) ? 'csv' : null;
    if (!format) { setError('Use a .csv or .json file. In Excel or Google Sheets, choose File → Download → CSV.'); return; }
    if (f.size > 1_000_000) { setError('That file is too big. Keep it under 1 MB.'); return; }
    const text = await f.text();
    setFile({ name: f.name, format, text });
    setBusy(true);
    try { setCheck(await api.importMenu({ format, text, mode: 'add', dry_run: true })); } catch (err) { setError(err.message); }
    setBusy(false);
  };

  const go = async () => {
    if (mode === 'replace' && !window.confirm('Replace your whole menu with this file? Every section and item on it now is deleted.')) return;
    setBusy(true);
    setError('');
    try {
      const r = await api.importMenu({ format: file.format, text: file.text, mode, dry_run: false });
      if (r.imported) { onImported(r); return; }
      setCheck(r);
    } catch (err) { setError(err.message); }
    setBusy(false);
  };

  const clean = check && check.problem_count === 0;
  return (
    <Sheet open={open} onClose={onClose} title="Import a menu"
      footer={<>
        <span className="flex-1" />
        <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
        <button type="button" className="btn btn-primary" onClick={go} disabled={busy || !clean || check.preview.items === 0}>
          {busy && check ? 'Importing…' : 'Import'}
        </button>
      </>}>
      <div className="space-y-4">
        <p className="text-sm text-ink-soft">
          Already have your menu in a spreadsheet? Save it as CSV with a row of column names first:
          <strong> section</strong> and <strong>name</strong>, and any of description, prices, tags, allergens, sold_out, featured.
        </p>
        <ul className="text-sm text-ink-soft list-disc pl-5 space-y-0.5">
          <li>Prices: <code>4.50</code>, or sizes like <code>Small 4.50; Large 5.50</code></li>
          <li>Tags and allergens: separated by semicolons, like <code>Milk; Tree nuts</code></li>
          <li>sold_out, featured: <code>yes</code> or leave blank</li>
        </ul>
        <button type="button" className="text-sm underline text-ink-soft" onClick={downloadExample}>Download an example CSV</button>

        <label className="block">
          <span className="btn btn-ghost cursor-pointer">{file ? 'Choose a different file' : 'Choose a file'}</span>
          <input type="file" accept=".csv,.json,.txt,text/csv,application/json" className="sr-only" onChange={pick} />
          {file && <span className="ml-2 text-sm text-muted">{file.name}</span>}
        </label>

        {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}
        {busy && !check && <p className="text-sm text-muted">Checking the file…</p>}

        {check && check.problem_count > 0 && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm space-y-1">
            <p className="font-semibold text-red-800">
              {check.problem_count} thing{check.problem_count === 1 ? '' : 's'} to fix in the file first. Nothing was imported.
            </p>
            <ul className="list-disc pl-5 text-red-800">
              {check.problems.map((p) => <li key={p}>{p}</li>)}
            </ul>
            {check.problem_count > check.problems.length && <p className="text-red-800">…and {check.problem_count - check.problems.length} more.</p>}
          </div>
        )}

        {clean && (
          <div className="space-y-3">
            <div className="rounded-lg border border-line bg-paper px-3 py-2 text-sm">
              <p className="font-semibold">
                Found {check.preview.items} item{check.preview.items === 1 ? '' : 's'} in {check.preview.sections.length} section{check.preview.sections.length === 1 ? '' : 's'}
                {check.preview.theme && ', plus colors and fonts'}:
              </p>
              <ul className="mt-1 space-y-0.5">
                {check.preview.sections.map((s) => (
                  <li key={s.name}>
                    <strong>{s.name}</strong> <span className="text-muted">({s.items})</span>
                    {s.sample.length > 0 && <span className="text-ink-soft"> · {s.sample.join(', ')}{s.items > s.sample.length ? '…' : ''}</span>}
                  </li>
                ))}
              </ul>
            </div>
            {hasMenu && (
              <fieldset className="space-y-1.5">
                <legend className="text-sm font-semibold mb-1">Your current menu</legend>
                <label className="flex items-start gap-2">
                  <input type="radio" name="import-mode" checked={mode === 'add'} onChange={() => setMode('add')} className="mt-1" />
                  <span><strong>Keep it</strong> and add these as new sections.</span>
                </label>
                <label className="flex items-start gap-2">
                  <input type="radio" name="import-mode" checked={mode === 'replace'} onChange={() => setMode('replace')} className="mt-1" />
                  <span><strong>Replace it</strong> with this file (good if you started from a sample menu).</span>
                </label>
              </fieldset>
            )}
          </div>
        )}
      </div>
    </Sheet>
  );
}
