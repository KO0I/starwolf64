export async function sha256(bytes) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(v=>v.toString(16).padStart(2,'0')).join('');
}
export function safePath(path) {
  return typeof path==='string'&&path.length>0&&!path.startsWith('/')&&!/[\\:\0]/.test(path)&&
    path.split('/').every(part=>part&&part!=='.'&&part!=='..');
}
export async function fetchVerified(base,path,metadata) {
  if(!safePath(path)||!Number.isSafeInteger(metadata?.size)||metadata.size<0||metadata.size>64*1024*1024||
      !/^[0-9a-f]{64}$/.test(metadata.sha256)) throw Error('Invalid game-file description. Reload the page.');
  const url = new URL(path,base);
  const key = new URL(url); key.searchParams.set('starwolf-sha256',metadata.sha256);
  const cacheName = 'starwolf-resources-v1';
  const verify = async (bytes) => {
    return bytes.length===metadata.size && (await sha256(bytes))===metadata.sha256;
  };
  let cache;
  try {
    if(typeof caches !== 'undefined' && caches && typeof caches.open === 'function') {
      cache = await caches.open(cacheName);
    }
  } catch (_) { cache = undefined; }
  if(cache) {
    try {
      const cachedResp = await cache.match(key);
      if(cachedResp) {
        const cachedBytes = new Uint8Array(await cachedResp.arrayBuffer());
        if(await verify(cachedBytes)) {
          return cachedBytes;
        }
        await cache.delete(key);
      }
    } catch (_) {}
  }
  const response = await fetch(url,{cache:'no-cache'});
  if(!response.ok) throw Error('A game file could not be loaded. Reload and try again.');
  const netBytes = new Uint8Array(await response.arrayBuffer());
  if(!await verify(netBytes)) throw Error('Game files failed verification. Reload the page and try again.');
  if(cache) {
    try {
      const respToCache = new Response(netBytes, {status:200, headers:{'Content-Type':'application/octet-stream'}});
      await cache.put(key, respToCache);
      for(const request of await cache.keys()){
        const prior=new URL(request.url);prior.searchParams.delete('starwolf-sha256');
        if(prior.href===url.href && request.url!==key.href)await cache.delete(request);
      }
    } catch (_) {}
  }
  return netBytes;
}
export const archiveNames=['sf64.o2r','starship.o2r','wolfen.o2r'];
export function validateArchives(archives) {
  if(!Array.isArray(archives)||archives.length!==archiveNames.length||
      new Set(archives.map(a=>a?.name)).size!==archiveNames.length||
      archives.some(a=>!archiveNames.includes(a?.name)||(!ArrayBuffer.isView(a.bytes)||Object.prototype.toString.call(a.bytes)!=='[object Uint8Array]')||!a.bytes.length))
    throw Error('Prepared game files are incomplete. Please prepare the ROM again.');
}
