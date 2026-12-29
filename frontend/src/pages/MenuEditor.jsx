import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  DndContext, KeyboardSensor, PointerSensor, TouchSensor, closestCenter, useSensor, useSensors,
} from '@dnd-kit/core';
import {
  SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { api, formatPrice } from '../lib/api';
import ItemSheet from '../components/ItemSheet';
import SectionSheet from '../components/SectionSheet';
import ImportSheet from '../components/ImportSheet';
import ScreenPreviews from '../components/ScreenPreviews';
import StorySheet from '../components/StorySheet';
import { statusFields } from '../components/StaffScreen';
import Switch from '../components/Switch';
import { Link } from 'react-router-dom';

// The owner's menu: sections and their items, in the order customers see
// them. Drag the ⠿ handles to reorder; the switch on each row is the
// one-tap sold-out control. Everything saves as it changes.
export default function MenuEditor() {
  const qc = useQueryClient();
  const { data: menu, isLoading, error } = useQuery({ queryKey: ['menu'], queryFn: api.menu });
  const [itemSheet, setItemSheet] = useState(null);       // {item, sectionId}
  const [sectionSheet, setSectionSheet] = useState(null); // {section}
  const [importing, setImporting] = useState(false);
  const [story, setStory] = useState(false);              // the Instagram story sheet
  const [showPreview, setShowPreview] = useState(false);   // phones and tablets: previews on request
  const [imported, setImported] = useState('');
  // Which location's marks the list shows and sets. null = the main one,
  // whose marks are the items' own.
  const [at, setAt] = useState(null);
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.locations });
  const atLoc = locations.find((l) => l.id === at);
  const elsewhere = !!atLoc && !atLoc.is_primary;
  const { data: states } = useQuery({ queryKey: ['loc-items', at], queryFn: () => api.locationItems(at), enabled: elsewhere });
  const shown = useMemo(() => {
    if (!menu || !elsewhere || !states) return menu;
    return { ...menu, sections: menu.sections.map((s) => ({ ...s, items: s.items.map((i) => {
      const st = states[String(i.id)] || { status: 'available', prices: null };
      return { ...i, ...statusFields(st.status), square_sold_out: false, location_prices: st.prices,
        prices: st.prices || i.prices };
    }) })) };
  }, [menu, elsewhere, states]);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 120, tolerance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const setMenu = (fn) => qc.setQueryData(['menu'], (m) => (m ? fn(m) : m));
  const refresh = () => qc.invalidateQueries({ queryKey: ['menu'] });

  // The sold-out switch flips on screen at once, then saves.
  const toggleSoldOut = useMutation({
    mutationFn: ({ id, value }) => (elsewhere
      ? api.setItemAt(at, id, { status: value ? 'sold_out' : 'available' })
      : api.updateItem(id, { is_sold_out: value })),
    onMutate: ({ id, value }) => {
      if (elsewhere) {
        qc.setQueryData(['loc-items', at], (st) => (st ? { ...st, [id]: { ...(st[id] || {}), status: value ? 'sold_out' : 'available' } } : st));
        return;
      }
      setMenu((m) => ({
        ...m, sections: m.sections.map((s) => ({ ...s, items: s.items.map((i) => (i.id === id ? { ...i, is_sold_out: value, ...(value ? { is_coming_soon: false } : {}) } : i)) })),
      }));
    },
    onSettled: () => { qc.invalidateQueries({ queryKey: ['loc-items', at] }); qc.invalidateQueries({ queryKey: ['preview'] }); },
    onError: refresh,
  });

  if (isLoading) return <p className="text-muted">Loading your menu…</p>;
  if (error) return <p className="text-red-700">{error.message}</p>;

  const sections = (shown || menu).sections;
  const brandItem = (id) => menu.sections.flatMap((s) => s.items).find((i) => i.id === id);

  const onSectionDragEnd = async ({ active, over }) => {
    if (!over || active.id === over.id) return;
    const from = sections.findIndex((s) => s.id === active.id);
    const to = sections.findIndex((s) => s.id === over.id);
    const next = arrayMove(sections, from, to);
    setMenu((m) => ({ ...m, sections: next }));
    try { qc.setQueryData(['menu'], await api.orderSections(next.map((s) => s.id))); } catch { refresh(); }
  };

  const onItemDragEnd = (section) => async ({ active, over }) => {
    if (!over || active.id === over.id) return;
    const from = section.items.findIndex((i) => i.id === active.id);
    const to = section.items.findIndex((i) => i.id === over.id);
    const items = arrayMove(section.items, from, to);
    setMenu((m) => ({ ...m, sections: m.sections.map((s) => (s.id === section.id ? { ...s, items } : s)) }));
    try { qc.setQueryData(['menu'], await api.orderItems(section.id, items.map((i) => i.id))); } catch { refresh(); }
  };

  const saveItem = async (fields) => {
    const { item, sectionId } = itemSheet;
    // At a location other than the main one, the status and any price of
    // its own are that location's; everything else is the menu's.
    const { location_prices: ownPrices, ...menuFields } = fields;
    const status = menuFields.status;
    if (elsewhere) delete menuFields.status;
    let id = item?.id;
    if (item) {
      const { section_id: newSection, ...rest } = menuFields;
      if (item.square_item_id) { delete rest.name; delete rest.description; delete rest.prices; }
      await api.updateItem(item.id, rest);
      if (newSection !== item.section_id) await api.moveItem(item.id, newSection);
    } else {
      id = (await api.createItem({ ...menuFields, section_id: menuFields.section_id ?? sectionId })).id;
    }
    if (elsewhere) {
      await api.setItemAt(at, id, { status, ...(ownPrices ? { prices: ownPrices } : { own_prices: false }) });
      qc.invalidateQueries({ queryKey: ['loc-items', at] });
    }
    qc.invalidateQueries({ queryKey: ['preview'] });
    setItemSheet(null);
    refresh();
  };

  const deleteItem = async (item) => {
    if (!window.confirm(`Delete “${item.name}”? This can't be undone.`)) return;
    await api.deleteItem(item.id);
    setItemSheet(null);
    refresh();
  };

  const saveSection = async (fields) => {
    const { section } = sectionSheet;
    if (section) await api.updateSection(section.id, fields);
    else await api.createSection(fields);
    setSectionSheet(null);
    refresh();
  };

  const deleteSection = async (section, count) => {
    const msg = count
      ? `Delete “${section.name}” and its ${count} item${count === 1 ? '' : 's'}? This can't be undone.`
      : `Delete “${section.name}”?`;
    if (!window.confirm(msg)) return;
    await api.deleteSection(section.id);
    setSectionSheet(null);
    refresh();
  };

  const itemCount = sections.reduce((n, s) => n + s.items.length, 0);
  const soldOut = sections.reduce((n, s) => n + s.items.filter((i) => (i.is_sold_out || i.square_sold_out) && !i.is_coming_soon && !i.is_hidden).length, 0);

  return (
    <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_300px] lg:gap-10 lg:items-start">
    <div className="min-w-0">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold">Menu</h1>
          <p className="text-sm text-muted">
            {itemCount} item{itemCount === 1 ? '' : 's'} in {sections.length} section{sections.length === 1 ? '' : 's'}
            {soldOut > 0 && <> · <span className="text-warn font-semibold">{soldOut} sold out</span></>}
          </p>
        </div>
        <div className="flex flex-wrap justify-end gap-2 ml-auto">
          <button type="button" className="btn btn-ghost whitespace-nowrap lg:hidden" onClick={() => setShowPreview((v) => !v)} aria-expanded={showPreview}>
            {showPreview ? 'Hide preview' : 'Preview'}
          </button>
          <button type="button" className="btn btn-ghost whitespace-nowrap" onClick={() => setStory(true)}>Post to Instagram</button>
          <button type="button" className="btn btn-ghost whitespace-nowrap" onClick={() => setImporting(true)}>Import</button>
          <button type="button" className="btn btn-ghost whitespace-nowrap" onClick={() => setSectionSheet({ section: null })}>+ Section</button>
        </div>
      </div>
      <SquareBanner />
      {locations.length > 1 && (
        <div className="mb-4 rounded-card border border-line bg-white px-3 py-2.5">
          <div className="text-xs font-bold uppercase tracking-widest text-muted mb-1.5">Sold out and prices at</div>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Location">
            {locations.map((l) => {
              const on = (at ?? locations.find((x) => x.is_primary)?.id) === l.id;
              return (
                <button key={l.id} type="button" aria-pressed={on} onClick={() => setAt(l.is_primary ? null : l.id)}
                  className={`px-3 py-1.5 rounded-full text-sm font-semibold border ${on ? 'bg-ink text-white border-ink' : 'bg-white text-ink-soft border-line'}`}>
                  {l.name}{l.is_primary && <span className="font-normal opacity-70"> · main</span>}
                </button>
              );
            })}
          </div>
          {elsewhere && <p className="text-xs text-muted mt-1.5">Names, sections and photos are the same everywhere. Sold out, coming soon, hidden, and prices here are {atLoc.name}’s own.</p>}
        </div>
      )}
      {showPreview && (
        <div className="lg:hidden mb-5 rounded-card border border-line bg-white p-4">
          <ScreenPreviews menu={menu} />
        </div>
      )}
      {imported && <p role="status" className="text-sm text-ok mb-4">{imported}</p>}

      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onSectionDragEnd}>
        <SortableContext items={sections.map((s) => s.id)} strategy={verticalListSortingStrategy}>
          <div className="space-y-4">
            {sections.map((s) => (
              <SectionCard key={s.id} section={s} sensors={sensors}
                onEdit={() => setSectionSheet({ section: s })}
                onAddItem={() => setItemSheet({ item: null, sectionId: s.id })}
                onEditItem={(item) => setItemSheet(elsewhere
                  ? { item: { ...brandItem(item.id), ...statusFields(item.status) }, sectionId: s.id, locationPrices: item.location_prices }
                  : { item, sectionId: s.id })}
                onToggleSoldOut={(item, value) => toggleSoldOut.mutate({ id: item.id, value })}
                onItemDragEnd={onItemDragEnd(s)} />
            ))}
          </div>
        </SortableContext>
      </DndContext>

      {sections.length === 0 && (
        <div className="text-center border border-dashed border-line rounded-card py-12">
          <p className="text-muted">No sections yet.</p>
          <button type="button" className="btn btn-primary mt-3" onClick={() => setSectionSheet({ section: null })}>Add your first section</button>
        </div>
      )}

      <ItemSheet open={!!itemSheet} item={itemSheet?.item} sectionId={itemSheet?.sectionId} sections={sections} altLanguage={menu.store.alt_language}
        location={elsewhere ? atLoc.name : null} locationPrices={itemSheet?.locationPrices || null}
        onClose={() => setItemSheet(null)} onSave={saveItem} onDelete={deleteItem} />
      <StorySheet open={story} onClose={() => setStory(false)} store={menu.store} locations={locations} at={at} />
      <ImportSheet open={importing}hasMenu={itemCount > 0 || sections.length > 0} onClose={() => setImporting(false)}
        onImported={(r) => {
          setImporting(false);
          setImported(`Imported ${r.preview.items} item${r.preview.items === 1 ? '' : 's'}${r.preview.theme ? ', with colors and fonts' : ''}.`);
          qc.invalidateQueries({ queryKey: ['menu'] });
          if (r.preview.theme) qc.invalidateQueries({ queryKey: ['me'] });
        }} />
      <SectionSheet open={!!sectionSheet} section={sectionSheet?.section} altLanguage={menu.store.alt_language}
        onClose={() => setSectionSheet(null)} onSave={saveSection} onDelete={deleteSection} />
    </div>
    <aside className="hidden lg:block sticky top-20 max-h-[calc(100dvh-6rem)] overflow-y-auto pb-4 pr-1">
      <ScreenPreviews menu={menu} />
    </aside>
    </div>
  );
}

function Handle({ listeners, attributes, label }) {
  return (
    <button type="button" {...attributes} {...listeners} aria-label={label}
      className="touch-none cursor-grab active:cursor-grabbing text-muted px-1.5 py-2 text-lg leading-none select-none">
      ⠿
    </button>
  );
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const clock12 = (t) => { const [h, m] = t.split(':').map(Number); return `${h % 12 || 12}${m ? `:${String(m).padStart(2, '0')}` : ''} ${h < 12 ? 'am' : 'pm'}`; };

// "Mon–Fri 6–11 am", for a section shown only at certain times.
export function hoursText(s) {
  const parts = [];
  if (s.days?.length) parts.push(s.days.length === 5 && s.days.every((d, i) => d === i) ? 'Mon–Fri' : s.days.map((d) => DAY_NAMES[d]).join(', '));
  if (s.start_time && s.end_time) parts.push(`${clock12(s.start_time)}–${clock12(s.end_time)}`);
  else if (s.start_time) parts.push(`from ${clock12(s.start_time)}`);
  else if (s.end_time) parts.push(`until ${clock12(s.end_time)}`);
  return parts.join(' ');
}

function SectionCard({ section, sensors, onEdit, onAddItem, onEditItem, onToggleSoldOut, onItemDragEnd }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: section.id });
  const style = { transform: CSS.Transform.toString(transform), transition, zIndex: isDragging ? 10 : undefined };

  return (
    <section ref={setNodeRef} style={style}
      className={`bg-white border border-line rounded-card ${isDragging ? 'shadow-lg' : ''} ${section.is_hidden ? 'opacity-70' : ''}`}>
      <div className="flex items-center gap-1 pl-1 pr-3 py-2 border-b border-line">
        <Handle listeners={listeners} attributes={attributes} label={`Move section ${section.name}`} />
        <button type="button" onClick={onEdit} className="flex-1 text-left min-w-0 py-1">
          <span className="font-bold text-lg">{section.name}</span>
          {section.is_hidden && <span className="ml-2 text-xs font-semibold uppercase tracking-wide text-muted">Hidden</span>}
          {hoursText(section) && <span className="ml-2 text-xs font-semibold rounded-full bg-soon/10 text-soon px-2 py-0.5 align-middle">{hoursText(section)}</span>}
          {section.description && <span className="block text-sm text-muted truncate">{section.description}</span>}
        </button>
        <button type="button" onClick={onEdit} className="text-sm text-ink-soft underline">Edit</button>
      </div>

      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onItemDragEnd}>
        <SortableContext items={section.items.map((i) => i.id)} strategy={verticalListSortingStrategy}>
          <ul className="divide-y divide-line">
            {section.items.map((item) => (
              <ItemRow key={item.id} item={item} onEdit={() => onEditItem(item)}
                onToggleSoldOut={(v) => onToggleSoldOut(item, v)} />
            ))}
          </ul>
        </SortableContext>
      </DndContext>

      <button type="button" onClick={onAddItem} className="w-full text-left px-4 py-3 text-sm font-semibold text-ink-soft border-t border-line">
        + Add item
      </button>
    </section>
  );
}

function ItemRow({ item, onEdit, onToggleSoldOut }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: item.id });
  const style = { transform: CSS.Transform.toString(transform), transition, zIndex: isDragging ? 10 : undefined };
  const prices = item.prices.map((p) => (p.label ? `${p.label} ${formatPrice(p.amount)}` : formatPrice(p.amount))).join(' · ');

  return (
    <li ref={setNodeRef} style={style} className={`flex items-center gap-1 pl-1 pr-3 py-2 bg-white ${isDragging ? 'shadow-lg relative' : ''}`}>
      <Handle listeners={listeners} attributes={attributes} label={`Move ${item.name}`} />
      <button type="button" onClick={onEdit} className="flex-1 text-left min-w-0 py-1">
        <span className={`font-semibold ${(item.is_sold_out || item.square_sold_out) && !item.is_coming_soon ? 'line-through text-muted' : item.is_hidden ? 'text-muted' : ''}`}>{item.name}</span>
        {item.square_item_id && <span className="ml-2 text-[10px] font-bold uppercase tracking-wide text-ink-soft border border-line rounded px-1 py-0.5 align-middle" title="Comes from Square">Square</span>}
        {item.is_featured && <span className="ml-1.5 text-brand" title="Featured">★</span>}
        {item.is_hidden && <span className="ml-2 text-xs font-semibold uppercase tracking-wide text-muted">Hidden</span>}
        {item.is_coming_soon && !item.is_hidden && <span className="ml-2 text-xs font-semibold uppercase tracking-wide text-soon">Coming soon</span>}
        {(prices || item.tags.length > 0) && (
          <span className="block text-sm text-muted truncate">
            {prices}{prices && item.tags.length > 0 && ' · '}{item.tags.join(', ')}
          </span>
        )}
      </button>
      {item.square_sold_out ? (
        // Square's mark wins and can't be switched off from here.
        <span className="w-14 text-center text-[10px] font-bold uppercase tracking-wide leading-tight text-warn">Sold out<br />in Square</span>
      ) : (
        <div className="flex flex-col items-center gap-0.5">
          <Switch checked={item.is_sold_out} onChange={onToggleSoldOut} label={`${item.name} sold out`} tone="warn" />
          <span className={`text-[10px] font-semibold uppercase tracking-wide ${item.is_sold_out ? 'text-warn' : 'text-muted'}`}>
            {item.is_sold_out ? 'Sold out' : 'On'}
          </span>
        </div>
      )}
    </li>
  );
}

// A line at the top of the menu: connected to Square (and to which
// location), or a pointer for shops that keep their items in Square.
function SquareBanner() {
  const { data: st } = useQuery({ queryKey: ['square'], queryFn: api.squareStatus, staleTime: 30_000 });
  if (!st?.available) return null;
  if (!st.connected || !st.location_id) {
    return (
      <p className="text-sm text-ink-soft mb-4">
        Keep your items in Square? <Link to="/app/square" className="underline font-semibold">Connect it</Link> and this menu follows it by itself.
      </p>
    );
  }
  return (
    <Link to="/app/square" className="flex items-center gap-2 mb-4 rounded-card border border-line bg-white px-3 py-2 text-sm">
      <span aria-hidden className={`inline-block w-2 h-2 rounded-full ${st.needs_reconnect ? 'bg-warn' : 'bg-ok'}`} />
      <span className="flex-1">{st.needs_reconnect ? 'Square needs reconnecting' : `In step with Square · ${st.location_name}`}</span>
      <span className="underline text-ink-soft">Settings</span>
    </Link>
  );
}
