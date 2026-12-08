import {offlineEmulatorPath,offlineSnapshot} from './offline.mjs';

const base = new URL(self.registration.scope);
self.addEventListener('install', event=>event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event=>event.waitUntil(self.clients.claim()));

function isolated(response, head) {
  if (!response.status) return response;
  const headers = new Headers(response.headers);
  headers.set('Cross-Origin-Opener-Policy','same-origin');
  headers.set('Cross-Origin-Embedder-Policy','require-corp');
  headers.set('Cross-Origin-Resource-Policy','same-origin');
  return new Response(head ? null : response.body,{status:response.status,statusText:response.statusText,headers});
}

async function cached(url) {
  const saved = await offlineSnapshot(base).catch(()=>null);
  if (!saved) return undefined;
  if (url.pathname===base.pathname) url = new URL('index.html',base);
  url.search = '';
  return caches.match(url,{cacheName:saved.cache});
}

async function load(request, url) {
  const head = request.method==='HEAD';
  if (url.pathname.startsWith(base.pathname+offlineEmulatorPath)) {
    return isolated(await cached(url) || new Response(null,{status:404}),head);
  }
  if (self.navigator.onLine===false) {
    const stored = await cached(url);
    if (stored) return isolated(stored,head);
  }
  try {
    const response = await fetch(request);
    if (response.status<500) return isolated(response,head);
    return isolated(await cached(url) || response,head);
  } catch {
    const stored = await cached(url);
    return stored ? isolated(stored,head) : Response.error();
  }
}

self.addEventListener('fetch', event=>{
  const {request} = event;
  const url = new URL(request.url);
  if ((request.method==='GET' || request.method==='HEAD') &&
      url.origin===base.origin && url.pathname.startsWith(base.pathname) &&
      (request.cache!=='only-if-cached' || request.mode==='same-origin')) {
    event.respondWith(load(request,url));
  }
});
