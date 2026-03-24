const CACHE = 'goshi-chess-v1';
const ASSETS = [
  './kids_chess.html',
  './kids_chess.css',
  './kids_chess.js',
  './kids_chess.webmanifest'
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  );
});

self.addEventListener('fetch', (event) => {
  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request).then((res) => {
      const cloned = res.clone();
      caches.open(CACHE).then((cache) => cache.put(event.request, cloned));
      return res;
    }).catch(() => cached))
  );
});
