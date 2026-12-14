const CACHE='skarfnet-shell-v1';
const SHELL=['/','/manifest.json','/css/app.css','/js/app.js','/assets/icon.svg'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k))))));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(u.origin!==location.origin)return;
 if(e.request.method==='GET'&&u.pathname.startsWith('/api/')){
   e.respondWith(fetch(e.request).then(r=>{if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy))}return r}).catch(async()=>await caches.match(e.request)||new Response(JSON.stringify({detail:'Offline: no previously cached local data for this view.'}),{status:503,headers:{'Content-Type':'application/json'}})));
   return;
 }
 if(e.request.method==='GET')e.respondWith(fetch(e.request).then(r=>{if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy))}return r}).catch(()=>caches.match(e.request).then(r=>r||caches.match('/'))));
});
