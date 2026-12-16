// Çevrimdışı açılabilmesi için: önce ağ, olmazsa son kaydedilen kopya.
const K='sulama-v1';
self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;
  e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open(K).then(x=>x.put(e.request.url.split('?')[0],c));return r})
  .catch(()=>caches.match(e.request.url.split('?')[0])))});
