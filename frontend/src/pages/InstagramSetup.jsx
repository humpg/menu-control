import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import StorySheet from '../components/StorySheet';
import { ProNote, usePlan } from '../components/Pro';

// Connecting Instagram, so "Post to Instagram" on the Menu page can put
// today's menu straight on the shop's story (backend app/instagram.py).
// Without it, the story sheet still shares or downloads the picture.
const ERRORS = {
  expired: 'That took too long, or the link was used already. Try connecting again.',
  declined: 'Instagram wasn’t connected: access wasn’t allowed.',
  publish: 'Instagram was connected without permission to post. Connect again and leave posting switched on.',
  instagram: 'Instagram didn’t accept the connection. Try again in a moment.',
};

export default function InstagramSetup() {
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const { data: st, isLoading } = useQuery({ queryKey: ['instagram'], queryFn: api.instagramStatus });
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: api.me });
  const { data: menu } = useQuery({ queryKey: ['menu'], queryFn: api.menu });
  const { data: locations = [] } = useQuery({ queryKey: ['locations'], queryFn: api.locations });
  const owner = me?.user?.role !== 'manager';
  const [error, setError] = useState(ERRORS[params.get('error')] || '');
  const [busy, setBusy] = useState(false);
  const [story, setStory] = useState(false);
  const { pro } = usePlan();

  const connect = async () => {
    setBusy(true);
    setError('');
    try { window.location.assign((await api.instagramConnect()).url); } catch (e) { setError(e.message); setBusy(false); }
  };
  const disconnect = async () => {
    if (!window.confirm('Disconnect Instagram? Stories already posted stay on Instagram. You can still share or download the picture.')) return;
    await api.instagramDisconnect();
    qc.invalidateQueries({ queryKey: ['instagram'] });
  };

  if (isLoading || !st) return <p className="text-muted">Loading…</p>;
  return (
    <div className="space-y-5">
      <div>
        <Link to="/app" className="text-sm text-ink-soft underline">← Menu</Link>
        <h1 className="text-2xl font-bold mt-2">Instagram</h1>
        <p className="text-sm text-muted mt-1">
          Put today’s menu on your Instagram story in one tap: your specials first, in your colors and fonts, with a link to
          the full menu and allergens.
        </p>
      </div>

      {params.get('connected') && !error && <p role="status" className="text-sm text-ok">Instagram is connected.</p>}
      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">{error}</p>}

      {!st.available ? (
        <section className="bg-white border border-line rounded-card p-4 space-y-2 text-sm">
          <p>Posting straight to Instagram isn’t switched on yet.</p>
          <p className="text-ink-soft">
            Until it is, <strong>Post to Instagram</strong> on the Menu page makes the picture: on a phone, Share hands it to the
            Instagram app; on a computer, Download saves it to post yourself.
          </p>
        </section>
      ) : !st.connected ? (
        <section className="bg-white border border-line rounded-card p-4 space-y-3">
          <h2 className="font-bold">Connect your Instagram account</h2>
          <ul className="text-sm text-ink-soft list-disc pl-5 space-y-1">
            <li>It needs a <strong>professional</strong> account (Business or Creator). Switching is free, in Instagram’s settings.</li>
            <li>You’ll sign in on Instagram’s own page. Menu Control asks only to see the account’s name and to post to it.</li>
            <li>It posts only when you or a manager tap <strong>Post to my story</strong>. Nothing goes up by itself.</li>
          </ul>
          {!pro ? <ProNote>Posting straight to Instagram</ProNote>
            : owner ? <button type="button" className="btn btn-primary" onClick={connect} disabled={busy}>Connect Instagram</button>
            : <p className="text-sm text-muted">Only the shop’s owner can connect Instagram.</p>}
        </section>
      ) : (
        <section className="bg-white border border-line rounded-card p-4 space-y-3">
          <div className="flex items-start gap-3">
            <span aria-hidden className={`mt-1.5 inline-block w-2.5 h-2.5 rounded-full ${st.needs_reconnect ? 'bg-warn' : 'bg-ok'}`} />
            <div className="flex-1 min-w-0">
              <h2 className="font-bold">Connected{st.username ? ` as @${st.username}` : ''}</h2>
              <p className="text-sm text-ink-soft">{st.posts_today} stor{st.posts_today === 1 ? 'y' : 'ies'} posted in the last day.</p>
            </div>
          </div>
          {st.needs_reconnect && (
            <div className="rounded-lg border border-warn/40 bg-warn/10 px-3 py-2 text-sm">
              {st.last_error || 'Instagram stopped accepting Menu Control’s sign-in.'}{' '}
              {owner && <button type="button" className="underline font-semibold" onClick={connect}>Connect again</button>}
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            {menu && <button type="button" className="btn btn-primary" onClick={() => setStory(true)} disabled={st.needs_reconnect}>Post today’s menu</button>}
            {owner && <button type="button" className="btn btn-danger" onClick={disconnect}>Disconnect</button>}
          </div>
        </section>
      )}

      <section className="bg-white border border-line rounded-card p-4 text-sm space-y-2">
        <h2 className="font-bold text-base">What goes on the story</h2>
        <ul className="list-disc pl-5 space-y-1 text-ink-soft">
          <li>Your logo, today’s date and a headline you can change, then your featured items and the rest of the menu, as much as fits. Or pick one section, like today’s flavors.</li>
          <li>The menu customers see right now: sold-out items left out, coming soon marked, and each location’s own marks.</li>
          <li>A link to your full menu and allergen filter along the bottom. Instagram doesn’t let apps add a tappable link sticker, so add one yourself in Instagram if you want it.</li>
        </ul>
      </section>
      {menu && <StorySheet open={story} onClose={() => setStory(false)} store={menu.store} locations={locations} />}
    </div>
  );
}
