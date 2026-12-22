// Keeps a complete copy of the viewer on the device so it opens without a signal.
const CACHE = 'regs-1';
const url = p => new URL(p, self.registration.scope).href;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(clients.claim()));

// The page sends the current file list. Save every file first, then the index, then drop old files,
// so the saved copy is never a mix of two editions.
self.addEventListener('message', e => e.waitUntil((async () => {
  const c = await caches.open(CACHE), want = e.data.files.map(f => url('data/' + f));
  for (const u of want) if (!(await c.match(u))) await c.add(u);
  await c.add(new Request(url('./'), { cache: 'no-cache' }));
  await c.put(url('data/index.json'), new Response(e.data.index, { headers: { 'Content-Type': 'application/json' } }));
  for (const r of await c.keys()) if (r.url.includes('/data/') && !r.url.endsWith('/index.json') && !want.includes(r.url)) await c.delete(r);
  e.source.postMessage('saved');
})()));

const timed = (p, ms) => Promise.race([p, new Promise((_, no) => setTimeout(no, ms, new Error('slow')))]);

self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const page = e.request.mode === 'navigate', key = page ? url('./') : u.href;
  e.respondWith((async () => {
    const saved = await (await caches.open(CACHE)).match(key);
    if (saved && !page && !u.pathname.endsWith('/index.json')) return saved;
    try {
      const r = await (saved ? timed(fetch(e.request), 4000) : fetch(e.request));
      return r.ok || !saved ? r : saved;
    } catch (err) { if (saved) return saved; throw err; }
  })());
});
