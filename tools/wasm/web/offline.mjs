import {archiveNames,fetchVerified,sha256,validateArchives} from './files.mjs';
import {emulatorData,emulatorFiles} from './emulator-files.mjs';

const privateFile = path => 'https://starwolf-offline.invalid/'+path;
const catalog = base => 'starwolf-offline:'+base.href;
const snapshotPrefix = base => catalog(base)+':';
export const offlineEmulatorPath = 'offline-emulator/';
export const serviceWorkerPath = 'game-serviceworker.mjs';
const current = privateFile('current');
const types = {html:'text/html',mjs:'text/javascript',js:'text/javascript',css:'text/css',
  json:'application/json',wasm:'application/wasm',png:'image/png',jpg:'image/jpeg',svg:'image/svg+xml',
  txt:'text/plain',md:'text/plain',py:'text/plain'};

function fileResponse(path, bytes) {
  const extension = path.slice(path.lastIndexOf('.')+1);
  return new Response(bytes,{headers:{'Content-Type':types[extension] || 'application/octet-stream'}});
}

export async function offlineSnapshot(base) {
  const entry = await caches.match(current,{cacheName:catalog(base)});
  if (!entry) return null;
  const saved = await entry.json().catch(()=>null);
  return typeof saved?.cache==='string' && saved.cache.startsWith(snapshotPrefix(base)) &&
    await caches.has(saved.cache) ? saved : null;
}

export async function restoreOffline(saved, manifest) {
  if (saved.assetSetSha256!==manifest.modAssetSetSha256 || saved.romSha256!==manifest.rom.sha256) return null;
  if (!Array.isArray(saved.archives) || saved.archives.length!==archiveNames.length ||
      saved.archives.some(a=>!archiveNames.includes(a.name))) throw Error('The offline game files are incomplete.');
  const cache = await caches.open(saved.cache);
  async function read(name, size, hash) {
    const response = await cache.match(privateFile(name));
    const bytes = response && new Uint8Array(await response.arrayBuffer());
    if (!bytes || bytes.length!==size || await sha256(bytes)!==hash)
      throw Error('The offline game files failed verification.');
    return bytes;
  }
  const rom = await read('base.z64',manifest.rom.size,manifest.rom.sha256);
  const archives = await Promise.all(saved.archives.map(async a=>({...a,bytes:await read(a.name,a.size,a.sha256)})));
  validateArchives(archives);
  return {rom,archives};
}

export async function saveOffline(base, manifest, {rom,archives}, progress) {
  validateArchives(archives);
  const previous = await offlineSnapshot(base);
  const cacheName = snapshotPrefix(base)+crypto.randomUUID();
  const cache = await caches.open(cacheName);
  try {
    progress('Saving the player for offline use…');
    for (const [path, description] of Object.entries(manifest.files)) {
      const bytes = await fetchVerified(base,path,description);
      await cache.put(new URL(path,base),fileResponse(path,bytes));
    }
    await cache.put(new URL('site.json',base),fileResponse('site.json',JSON.stringify(manifest)));
    await cache.put(new URL('prepared-assets.json',base),
      fileResponse('prepared-assets.json',JSON.stringify({format:'starwolf64-prepared-v1',prepared:false})));

    const emulator = !!manifest.romDownloads?.reverse;
    if (emulator) {
      progress('Saving the Reverse campaign player…');
      for (const [path, description] of Object.entries(emulatorFiles)) {
        const bytes = await fetchVerified(emulatorData,path,description);
        await cache.put(new URL(offlineEmulatorPath+path,base),fileResponse(path,bytes));
      }
    }
    progress('Saving your prepared game on this device…');
    await cache.put(privateFile('base.z64'),fileResponse('base.z64',rom));
    const archived = [];
    for (const {name,bytes,sha256:hash} of archives) {
      await cache.put(privateFile(name),fileResponse(name,bytes));
      archived.push({name,size:bytes.length,sha256:hash || await sha256(bytes)});
    }
    const saved = {cache:cacheName,assetSetSha256:manifest.modAssetSetSha256,romSha256:manifest.rom.sha256,
      emulator,archives:archived};
    await (await caches.open(catalog(base))).put(current,fileResponse('current.json',JSON.stringify(saved)));
    if (previous) await caches.delete(previous.cache).catch(()=>{});
    return saved;
  } catch (error) {
    await caches.delete(cacheName).catch(()=>{});
    throw error;
  }
}

export async function removeOffline(base) {
  const saved = await offlineSnapshot(base);
  await (await caches.open(catalog(base))).delete(current);
  if (saved) await caches.delete(saved.cache);
}
