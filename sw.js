// Pagina: prima la rete, così il menù è aggiornato; senza rete, l'ultima copia salvata.
const C = 'menu-1', BASE = ['./', 'manifest.webmanifest', 'icona.png', 'icona-192.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(BASE)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x.startsWith('menu-') && x !== C).map(x => caches.delete(x)))).then(() => self.clients.claim())));

async function pagina(req) {
  const c = await caches.open(C);
  const rete = fetch(req.url, { cache: 'no-cache' }).then(r => {
    if (r.ok) return c.put('./', r.clone()).then(() => r);
    throw new Error(r.status);
  });
  rete.catch(() => {});
  const lenta = new Promise((_, no) => setTimeout(() => no(new Error('lenta')), 5000));
  try { return await Promise.race([rete, lenta]); }
  catch { return (await c.match('./')) || rete; }
}
async function fisso(req) {
  const c = await caches.open(C), h = await c.match(req);
  if (h) return h;
  const r = await fetch(req);
  if (r.ok || r.type === 'opaque') c.put(req, r.clone());
  return r;
}
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (e.request.mode === 'navigate') { if (u.href.startsWith(self.registration.scope)) e.respondWith(pagina(e.request)); return; }
  if (/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname) || /\/icona.*\.png$/.test(u.pathname) && u.origin === location.origin) e.respondWith(fisso(e.request));
});
