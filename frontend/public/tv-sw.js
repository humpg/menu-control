/* Offline start-up for TVs. Registered only by the /tv page, with scope
   /tv, so the dashboard and the website menu never run through it.

   A TV that is switched off at night often comes back before the Wi-Fi
   does. Without this, its browser shows a "no connection" page it never
   leaves. With it, the TV page loads from here and shows the last menu it
   saved (pages/Tv.jsx keeps that in localStorage).

   What it touches, and nothing else:
     - page loads under /tv   network first, the saved copy when offline
     - /assets/*              saved on first use (names change every build)
     - /media/*               slide pictures, saved on first use
   Never /api/*, never another site's address. */
const CACHE = 'mb-tv-v1';

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (key !== CACHE) await caches.delete(key);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (req.mode === 'navigate' && url.pathname.startsWith('/tv')) {
    event.respondWith((async () => {
      try {
        const res = await fetch(req);
        if (res.ok) (await caches.open(CACHE)).put('/tv', res.clone());
        return res;
      } catch {
        return (await caches.match('/tv')) || Response.error();
      }
    })());
    return;
  }

  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/media/')) {
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) (await caches.open(CACHE)).put(req, res.clone());
      return res;
    })());
  }
});
