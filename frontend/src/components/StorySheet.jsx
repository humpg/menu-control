import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import { defaultTitle, drawStory, loadImage, loadStoryFonts, shopDate, storyBlob } from '../lib/story';
import Sheet from './Sheet';
import Switch from './Switch';
import { ProNote, usePlan } from './Pro';

// Today's menu as an Instagram story (lib/story.js). Three ways out:
//   Post to Instagram  straight to the shop's story, once Instagram is
//                      connected (backend app/instagram.py)
//   Share              the phone's share sheet, where Instagram is one of
//                      the choices; works without connecting anything
//   Download           the picture, to post by hand
// The menu is the public one for the chosen location: exactly what
// customers see, sold-out marks and hours included.
export default function StorySheet({ open, onClose, store, locations = [], at = null }) {
  const canvas = useRef(null);
  const [loc, setLoc] = useState(null);
  const [sectionId, setSectionId] = useState('all');
  const [title, setTitle] = useState('');
  const [prices, setPrices] = useState(true);
  const [ready, setReady] = useState(false);
  const [fit, setFit] = useState(null);
  const [state, setState] = useState({ busy: false, msg: '', error: '' });
  const location = locations.find((l) => l.id === (loc ?? at)) || locations.find((l) => l.is_primary);
  const publicId = location?.public_id || store.public_id;

  const { data: menu } = useQuery({
    queryKey: ['story-menu', publicId], enabled: open && !!publicId, staleTime: 0, refetchOnWindowFocus: false,
    queryFn: () => fetch(`/api/public/menu/${publicId}`).then((r) => (r.ok ? r.json() : Promise.reject(new Error('The menu couldn’t be loaded.')))),
  });
  const { data: ig } = useQuery({ queryKey: ['instagram'], queryFn: api.instagramStatus, enabled: open, staleTime: 30_000 });
  const [logo, setLogo] = useState(null);

  useEffect(() => {
    if (!open) return;
    setState({ busy: false, msg: '', error: '' });
    setLoc(null);
  }, [open]);
  useEffect(() => {
    if (!menu) return;
    let live = true;
    setReady(false);
    Promise.all([loadStoryFonts(menu.store.theme), loadImage(menu.store.logo)]).then(([, img]) => {
      if (live) { setLogo(img); setReady(true); }
    });
    return () => { live = false; };
  }, [menu]);
  useEffect(() => { if (menu) setTitle(defaultTitle(menu, { sectionId })); }, [menu, sectionId]);

  const link = `${window.location.host}/m/${publicId}`;
  useEffect(() => {
    if (!ready || !menu || !canvas.current) return;
    setFit(drawStory(canvas.current, menu, { title, sectionId, prices, logo, link, dateText: shopDate(store.timezone) }));
  }, [ready, menu, title, sectionId, prices, logo, link, store.timezone]);

  const file = async () => {
    const blob = await storyBlob(canvas.current);
    const day = new Date().toISOString().slice(0, 10);
    return new File([blob], `${store.name.replace(/[^\w-]+/g, '-').toLowerCase()}-${day}.jpg`, { type: 'image/jpeg' });
  };
  const canShare = typeof navigator !== 'undefined' && !!navigator.canShare
    && navigator.canShare({ files: [new File([new Blob()], 'x.jpg', { type: 'image/jpeg' })] });

  const share = async () => {
    setState({ busy: true, msg: '', error: '' });
    try {
      await navigator.share({ files: [await file()], title: `${store.name}: today’s menu` });
      setState({ busy: false, msg: '', error: '' });
    } catch (e) {
      setState({ busy: false, msg: '', error: e?.name === 'AbortError' ? '' : 'This browser couldn’t share the picture. Use Download instead.' });
    }
  };
  const download = async () => {
    const f = await file();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(f);
    a.download = f.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
  };
  const post = async () => {
    setState({ busy: true, msg: 'Sending to Instagram…', error: '' });
    try {
      let p = await api.instagramPostStory(await file());
      // Instagram fetches the picture and gets it ready; that's usually a
      // few seconds, and can be a minute or two.
      for (let n = 0; p.status === 'posting' && n < 75; n += 1) {
        await new Promise((r) => setTimeout(r, 2000));
        p = await api.instagramPostStatus(p.id);
      }
      if (p.status === 'posted') setState({ busy: false, msg: `Posted to @${ig.username}’s story.`, error: '' });
      else if (p.status === 'posting') setState({ busy: false, msg: 'Instagram is still working on it. Check your story in a few minutes.', error: '' });
      else setState({ busy: false, msg: '', error: p.error || 'Instagram didn’t post it. Try again, or use Download.' });
    } catch (e) {
      setState({ busy: false, msg: '', error: e.message });
    }
  };

  const { pro } = usePlan();
  const connected = ig?.connected && !ig.needs_reconnect && pro;
  const sections = menu?.sections || [];
  return (
    <Sheet open={open} onClose={onClose} title="Post today’s menu to Instagram"
      footer={(
        <>
          {connected && <button type="button" className="btn btn-primary flex-1" onClick={post} disabled={!ready || state.busy}>Post to my story</button>}
          {canShare && <button type="button" className={`btn ${connected ? 'btn-ghost' : 'btn-primary'} flex-1`} onClick={share} disabled={!ready || state.busy}>Share…</button>}
          <button type="button" className={`btn ${connected || canShare ? 'btn-ghost' : 'btn-primary'} flex-1`} onClick={download} disabled={!ready || state.busy}>Download</button>
        </>
      )}>
      <div className="flex justify-center">
        <canvas ref={canvas} width={1080} height={1920} aria-label="The story picture"
          className={`w-[min(100%,250px)] aspect-[9/16] rounded-xl border border-line shadow-md bg-paper ${ready ? '' : 'opacity-40'}`} />
      </div>
      {fit?.left > 0 && (
        <p className="text-xs text-muted text-center -mt-2">{fit.left} more item{fit.left === 1 ? '' : 's'} didn’t fit, so it says “+ {fit.left} more”. Pick one section to show it all.</p>
      )}
      <label className="block">
        <span className="block text-sm font-semibold mb-1">Headline</span>
        <input className="field" value={title} maxLength={40} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label className="block">
          <span className="block text-sm font-semibold mb-1">What to show</span>
          <select className="field" value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
            <option value="all">Specials, then the menu</option>
            {sections.map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
          </select>
        </label>
        {locations.length > 1 ? (
          <label className="block">
            <span className="block text-sm font-semibold mb-1">Location</span>
            <select className="field" value={location?.id ?? ''} onChange={(e) => setLoc(Number(e.target.value))}>
              {locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          </label>
        ) : <div />}
      </div>
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-semibold">Prices</span>
        <Switch checked={prices} onChange={setPrices} label="Show prices" />
      </div>
      <p className="text-xs text-muted">Sold-out items are left out. The picture is today’s menu as customers see it now.</p>

      {state.msg && <p className="text-sm text-ok" role="status">{state.msg}</p>}
      {state.error && <p className="text-sm text-red-700" role="alert">{state.error}</p>}

      {ig?.available && !pro && <ProNote>Posting straight to your story</ProNote>}
      {ig?.available && pro && !connected && (
        <p className="text-sm text-ink-soft rounded-lg bg-paper border border-line px-3 py-2">
          {ig.needs_reconnect ? 'Instagram needs connecting again. ' : 'Post straight to your story from here: '}
          <Link to="/app/instagram" className="underline font-semibold">Connect Instagram</Link>
        </p>
      )}
      {!connected && (
        <p className="text-xs text-muted">
          {canShare ? 'Share opens your phone’s share sheet: pick Instagram, then Story.' : 'Download the picture, then add it to your story from the Instagram app.'}
        </p>
      )}
    </Sheet>
  );
}
