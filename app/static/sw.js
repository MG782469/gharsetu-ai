/* Serve the last good shell while the host wakes. Never cache API replies,
   uploaded documents, worker data or an infrastructure loading page. */
const CACHE = 'gharsetu-shell-v22';
const SHELL = ['/', '/chat', '/mic-check', '/static/mic-check.js?v=4', '/static/gs.css?v=3', '/static/chat.css?v=15', '/static/voice.js?v=4', '/static/chat.js?v=26',
  '/static/roles.js?v=7', '/static/icons.svg'];

const pages = new Map([['/', 'index.html'], ['/chat', 'chat.html'], ['/mic-check', 'mic-check.html']]);
function usable(path, response) {
  if (response.status !== 200 || response.redirected) return false;
  const type = response.headers.get('content-type') || '';
  if (pages.has(path)) return type.includes('text/html') &&
    response.headers.get('X-GharSetu-Page') === pages.get(path);
  return path.endsWith('.js') ? type.includes('javascript') :
    path.endsWith('.css') ? type.includes('text/css') : type.includes('image/svg');
}
self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const responses = await Promise.all(SHELL.map(async path => {
      const response = await fetch(path, {cache:'reload'});
      if (!usable(new URL(path, location.origin).pathname, response)) throw Error('Shell unavailable');
      return [path, response];
    }));
    await Promise.all(responses.map(([path, response]) => cache.put(path, response)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith('gharsetu-shell-') && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  const page = pages.has(url.pathname);
  const key = page ? url.pathname : url.pathname + url.search;
  if (!SHELL.includes(key)) return;
  const cache = caches.open(CACHE);
  const saved = cache.then(c => c.match(key));
  // Versioned assets were installed together. Avoid redundant requests on every chat open.
  if (!page) {
    e.respondWith(saved.then(r => r || fetch(e.request)));
    return;
  }
  const network = fetch(e.request);
  e.waitUntil(network.then(async response => {
    if (usable(key, response)) {
      const copy = response.clone();
      await (await cache).put(key, copy);
    }
  }).catch(() => {}));
  e.respondWith((async () => {
    const previous = await saved;
    if (!previous) return network;
    const fallback = new Promise(resolve => setTimeout(() => resolve(previous), 900));
    return Promise.race([network.then(r => usable(key, r) ? r : previous).catch(() => previous), fallback]);
  })());
});
