/* GharSetu offline shell: the chat opens even with no network, so a family can write and queue messages (🕓).
   Network first: when online the page and files always come fresh (a redeploy shows at once);
   the saved copy is used only when the network fails. API calls are never cached. */
const CACHE = 'gharsetu-shell-v9';
const SHELL = ['/', '/chat', '/mic-check', '/static/mic-check.js?v=2', '/static/gs.css?v=3', '/static/chat.css?v=8', '/static/voice.js?v=4', '/static/chat.js?v=14',
  '/static/roles.js?v=5', '/static/icons.svg'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith('gharsetu-shell-') && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (!['/', '/chat', '/mic-check'].includes(url.pathname) && !url.pathname.startsWith('/static/')) return;  // API, media, dashboard: network only
  // Keep trying the network, but do not block a returning visitor on a sleeping instance.
  const shell = caches.open(CACHE);
  const network = fetch(e.request);
  const shellPage = ['/', '/chat', '/mic-check'].includes(url.pathname);
  const usable = r => r.ok && (!shellPage || (r.headers.get('content-type') || '').includes('text/html'));
  e.waitUntil(network.then(async res => {
    if (usable(res) && res.status === 200) await (await shell).put(e.request, res.clone());
  }).catch(() => {}));
  e.respondWith((async () => {
    const saved = await (await shell).match(e.request, {ignoreSearch: shellPage});
    if (!saved) return network;
    if (url.pathname.startsWith('/static/')) return saved;
    const fallback = new Promise(resolve => setTimeout(() => resolve(saved), 900));
    return Promise.race([network.then(r => r.status >= 500 || r.status === 429 || (r.ok && !usable(r)) ? saved : r).catch(() => saved), fallback]);
  })());
});
