/* GharSetu offline shell: the chat opens even with no network, so a family can write and queue messages (🕓).
   Network first: when online the page and files always come fresh (a redeploy shows at once);
   the saved copy is used only when the network fails. API calls are never cached. */
const CACHE = 'gharsetu-shell-v7';
const SHELL = ['/chat', '/static/gs.css?v=3', '/static/chat.css?v=8', '/static/voice.js?v=3', '/static/chat.js?v=12',
  '/static/roles.js?v=5', '/static/icons.svg'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith('gharsetu-shell-') && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (!(url.pathname === '/chat' || url.pathname.startsWith('/static/'))) return;  // API, media, dashboard: network only
  // Keep trying the network, but do not block a returning visitor on a sleeping instance.
  const shell = caches.open(CACHE);
  const network = fetch(e.request);
  e.waitUntil(network.then(async res => {
    if (res.ok) await (await shell).put(e.request, res.clone());
  }).catch(() => {}));
  e.respondWith((async () => {
    const saved = await (await shell).match(e.request, {ignoreSearch: url.pathname === '/chat'});
    if (!saved) return network;
    const fallback = new Promise(resolve => setTimeout(() => resolve(saved), 1500));
    return Promise.race([network.then(r => r.status >= 500 ? saved : r).catch(() => saved), fallback]);
  })());
});
