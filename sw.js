// 📲 Service Worker — تطبيق «طيب المسلم»
// • الصفحة نفسها: من النت الأول (عشان توصل لآخر تحديث)، ولو النت قاطع أو بطيء أكتر من 3 ثواني → النسخة المحفوظة على الجهاز.
// • مكتبات Firebase والخط والرسوم البيانية: من المحفوظ على طول (ملفات ثابتة الإصدار) — ده اللي بيخلي الفتح سريع ومن غير نت.
// • بيانات Firestore وتسجيل الدخول: ما بتتخزنش هنا خالص، بتعدّي للنت زي ما هي.
// لو غيّرت أي ملف من ملفات «SHELL» زوّد رقم VERSION.
const VERSION = 'tayyib-v51';
const SHELL = ['./', './index.html', './manifest.webmanifest', './manifest-new.webmanifest', './icons/icon-192.png', './icons/icon-512.png'];
const STATIC_HOSTS = ['www.gstatic.com', 'fonts.googleapis.com', 'fonts.gstatic.com', 'cdnjs.cloudflare.com'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if(req.method !== 'GET') return;
  const url = new URL(req.url);
  if(url.origin === self.location.origin){
    if(url.pathname.includes('/market/')){ e.respondWith(marketFirst(req)); return; }   // 📰 دراسة السوق: آخر عدد من النت، ومن غير نت آخر نسخة (مشفّرة)
    const isPage = req.mode === 'navigate' || url.pathname.endsWith('/') || url.pathname.endsWith('.html');
    e.respondWith(isPage ? networkFirst(req) : cacheFirst(req));
    return;
  }
  if(STATIC_HOSTS.includes(url.hostname)) e.respondWith(cacheFirst(req));
  // أي حاجة تانية (Firestore / الدخول): ما بنلمسهاش
});

async function networkFirst(req){
  const cache = await caches.open(VERSION);
  try{
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3000);
    const res = await fetch(req.url, { signal: ctrl.signal, cache: 'no-cache', credentials: 'same-origin' });
    clearTimeout(timer);
    if(res && res.ok) cache.put(req, res.clone());
    return res;
  }catch(err){
    const hit = (await cache.match(req, { ignoreSearch: true })) || (await cache.match('./index.html')) || (await cache.match('./'));
    if(hit) return hit;
    throw err;
  }
}

async function marketFirst(req){
  const cache = await caches.open(VERSION);
  try{
    const res = await fetch(req.url, { cache: 'no-cache', credentials: 'same-origin' });
    if(res.ok) cache.put(req, res.clone());
    return res;
  }catch(err){
    const hit = await cache.match(req);
    if(hit) return hit;
    throw err;
  }
}

async function cacheFirst(req){
  const cache = await caches.open(VERSION);
  const hit = await cache.match(req);
  if(hit) return hit;
  const res = await fetch(req);
  if(res && (res.ok || res.type === 'opaque')) cache.put(req, res.clone());
  return res;
}
