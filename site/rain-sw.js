// Only the mixer page: fresh when online, the last copy when not.
const C = 'rain-mix-ccda6ef2', FILES = ['/rain-mix', '/rain-engine.js', '/rain-worklet.js', '/rain-mix.webmanifest', '/rain-logo.png', '/favicon.svg'];
addEventListener('install', e => e.waitUntil(caches.open(C).then(c => c.addAll(FILES)).then(() => skipWaiting())));
addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n.startsWith('rain-mix-') && n !== C).map(n => caches.delete(n)))).then(() => clients.claim())));
addEventListener('fetch', e => {
  const u = new URL(e.request.url); if (e.request.method !== 'GET' || u.origin !== location.origin || !FILES.includes(u.pathname)) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const k = r.clone(); e.waitUntil(caches.open(C).then(c => c.put(u.pathname, k))) } return r }).catch(() => caches.match(u.pathname)));
});
