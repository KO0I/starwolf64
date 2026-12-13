import {archiveNames, validateArchives} from '../../shared/files.mjs';
import {LOUNGE_TIMEOUT_MS} from './protocol.mjs';

const CHUNK_SIZE = 16 * 1024;
const MAX_ARCHIVE = 64 * 1024 * 1024;
const MAX_BUFFERED = 64 * 1024;
const ACK_WINDOW = 128 * 1024;
const SEND_WINDOW = 512 * 1024;
const MAX_QUEUED = 2 * 1024 * 1024;
const fingerprintPattern = /^[0-9a-f]{64}$/;
const cancelled = () => Object.assign(new Error('Game transfer cancelled.'), {name: 'AbortError'});

// The inbox is installed before either side waits for preparation or the channel to open.
function inbox(channel, signal) {
  const queue = [];
  let queued = 0, pending = null, failed = null;
  const fail = error => {
    if (failed) return;
    failed = error;
    if (pending) { const waiter = pending; pending = null; waiter.reject(error); }
  };
  const onMessage = event => {
    const data = event.data;
    const size = typeof data === 'string' ? data.length * 2 : data instanceof ArrayBuffer ? data.byteLength : ArrayBuffer.isView(data) ? data.byteLength : MAX_QUEUED + 1;
    if (queued + size > MAX_QUEUED) return fail(Error('Too much game data arrived at once.'));
    if (pending) { const waiter = pending; pending = null; waiter.resolve(data); }
    else { queue.push({data, size}); queued += size; }
  };
  const onClose = () => fail(Error('Game transfer connection closed before completion.'));
  const onError = () => fail(Error('Game transfer connection failed.'));
  const onAbort = () => fail(cancelled());
  channel.addEventListener('message', onMessage);
  channel.addEventListener('close', onClose);
  channel.addEventListener('error', onError);
  signal?.addEventListener('abort', onAbort, {once: true});
  if (signal?.aborted) onAbort();
  return {
    check() { if (failed) throw failed; },
    take() {
      if (failed) throw failed;
      if (!queue.length) return null;
      const item = queue.shift(); queued -= item.size; return item;
    },
    next(message = 'Game transfer stalled for ten minutes.') {
      if (failed) return Promise.reject(failed);
      if (queue.length) { const item = queue.shift(); queued -= item.size; return Promise.resolve(item.data); }
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => { pending = null; fail(Error(message)); reject(failed); }, LOUNGE_TIMEOUT_MS);
        pending = {resolve: value => { clearTimeout(timer); resolve(value); }, reject: error => { clearTimeout(timer); reject(error); }};
      });
    },
    dispose() {
      channel.removeEventListener('message', onMessage);
      channel.removeEventListener('close', onClose);
      channel.removeEventListener('error', onError);
      signal?.removeEventListener('abort', onAbort);
    },
  };
}
class RemoteTransferError extends Error {}

function control(data) {
  if (typeof data !== 'string' || data.length > 4096) throw Error('Invalid game transfer message.');
  let value;
  try { value = JSON.parse(data); } catch { throw Error('Invalid game transfer message.'); }
  if (!value || typeof value !== 'object' || Array.isArray(value) || typeof value.type !== 'string') throw Error('Invalid game transfer message.');
  if (value.type === 'error') throw new RemoteTransferError(typeof value.message === 'string' && value.message.length <= 200 ? value.message : 'The other player could not transfer the game.');
  return value;
}
function send(channel, message) { channel.send(typeof message === 'string' || message instanceof ArrayBuffer || ArrayBuffer.isView(message) ? message : JSON.stringify(message)); }
function abortable(promise, signal) {
  if (!signal) return promise;
  if (signal.aborted) return Promise.reject(cancelled());
  return new Promise((resolve, reject) => {
    const abort = () => { cleanup(); reject(cancelled()); };
    const cleanup = () => signal.removeEventListener('abort', abort);
    signal.addEventListener('abort', abort, {once: true});
    Promise.resolve(promise).then(value => { cleanup(); resolve(value); }, error => { cleanup(); reject(error); });
  });
}
function waitFor(channel, event, box, signal, timeout = LOUNGE_TIMEOUT_MS) {
  return new Promise((resolve, reject) => {
    let timer;
    const cleanup = () => { clearTimeout(timer); channel.removeEventListener(event, success); channel.removeEventListener('close', closed); channel.removeEventListener('error', closed); signal?.removeEventListener('abort', abort); };
    const success = () => { cleanup(); resolve(); };
    const closed = () => { cleanup(); reject(Error('Game transfer connection closed before completion.')); };
    const abort = () => { cleanup(); reject(cancelled()); };
    channel.addEventListener(event, success, {once: true});
    channel.addEventListener('close', closed, {once: true});
    channel.addEventListener('error', closed, {once: true});
    signal?.addEventListener('abort', abort, {once: true});
    let previousAmount = channel.bufferedAmount;
    let deadline = Date.now() + timeout;
    const interval = event === 'bufferedamountlow' ? Math.min(1000, timeout) : timeout;
    const checkIdle = () => {
      if (event === 'bufferedamountlow') {
        const amount = channel.bufferedAmount;
        if (amount <= channel.bufferedAmountLowThreshold) return success();
        if (amount < previousAmount) deadline = Date.now() + timeout;
        previousAmount = amount;
        if (Date.now() < deadline) {
          timer = setTimeout(checkIdle, interval);
          return;
        }
      }
      cleanup();
      reject(Error(event === 'open' ? 'The game transfer channel did not open.' : 'The connection stopped sending game files.'));
    };
    timer = setTimeout(checkIdle, interval);
    try { box.check(); if (channel.readyState === 'closed' || channel.readyState === 'closing') closed(); else if (event === 'open' && channel.readyState === 'open') success(); else if (event === 'bufferedamountlow' && channel.bufferedAmount <= channel.bufferedAmountLowThreshold) success(); } catch (error) { cleanup(); reject(error); }
  });
}
async function openChannel(channel, box, signal) {
  if (channel.ordered === false || channel.maxRetransmits != null || channel.maxPacketLifeTime != null) throw Error('Game transfer requires a reliable connection.');
  channel.binaryType = 'arraybuffer';
  if (channel.readyState !== 'open') await waitFor(channel, 'open', box, signal);
  box.check();
}
function checkFingerprint(value) {
  if (!fingerprintPattern.test(value || '')) throw Error('Game information is incomplete. Reload and try again.');
}
function reportError(channel, error) {
  if (channel.readyState === 'open') {
    try { send(channel, {type: 'error', message: String(error.message || 'Game transfer failed.').slice(0, 200)}); } catch {}
  }
}
function reportTransferFailure(channel, stage, error) {
  if (error instanceof RemoteTransferError) return error;
  const failure = error.name === 'AbortError' ? error : new Error(stage + ' ' + error.message, {cause:error});
  reportError(channel, failure);
  return failure;
}
function prepared(preparation) {
  if (preparation.phase !== 'ready') return false;
  try { validateArchives(preparation.archives); return true; } catch { return false; }
}

export async function servePreparedGame(channel, preparation, signal, onUplink = () => {}) {
  const box = inbox(channel, signal);
  let stage = 'Could not start the game upload.';
  try {
    if (!prepared(preparation)) throw Error('The host must prepare the game before sharing it.');
    const fingerprint = preparation.fingerprint;
    checkFingerprint(fingerprint);
    let archives = archiveNames.map(name => preparation.archives.find(a => a.name === name));
    if (archives.some(a => a.bytes.length > MAX_ARCHIVE)) throw Error('The prepared game files are too large to share.');
    await openChannel(channel, box, signal);
    stage = 'Could not agree on the game files with the guest.';
    const hello = control(await box.next('The guest did not start receiving game files within ten minutes.'));
    if (hello.type !== 'hello' || typeof hello.ready !== 'boolean') throw Error('Invalid game transfer request.');
    checkFingerprint(hello.fingerprint);
    if (hello.fingerprint !== fingerprint) throw Error('The players have different game versions. Reload both pages and try again.');
    if (hello.ready) send(channel, {type: 'skip'});
    else {
      if (hello.cached !== undefined) {
        if (!Array.isArray(hello.cached) || new Set(hello.cached).size !== hello.cached.length ||
            hello.cached.some(name => !archiveNames.includes(name))) throw Error('Invalid cached game description.');
        archives = archives.filter(a => !hello.cached.includes(a.name));
      }
      const ackWindow = hello.windowed === true ? ACK_WINDOW : 0;
      const window = ackWindow && hello.sliding === true ? SEND_WINDOW : ackWindow;
      let sent = 0, acknowledged = 0, measuredBytes = 0;
      const total = archives.reduce((sum,a)=>sum+a.bytes.length,0);
      let measuredAt = performance.now();
      const acknowledge = data => {
        const receipt = control(data);
        if (receipt.type !== 'received' || !Number.isSafeInteger(receipt.bytes) ||
            receipt.bytes <= acknowledged || receipt.bytes > sent) throw Error('Invalid game transfer acknowledgment.');
        const now = performance.now();
        acknowledged = receipt.bytes;
        if (now-measuredAt>=250) {
          onUplink(Math.round(1000*(acknowledged-measuredBytes)/(now-measuredAt)));
          measuredAt=now;measuredBytes=acknowledged;
        }
        if(acknowledged===total)onUplink(null);
      };
      const drain = () => { let item; while ((item = box.take())) acknowledge(item.data); };
      stage = 'Could not upload the game files.';
      onUplink(0);
      send(channel, {type: 'files', ackWindow, sliding:hello.sliding === true,
        files: archives.map(a => ({name: a.name, size: a.bytes.length}))});
      channel.bufferedAmountLowThreshold = MAX_BUFFERED / 2;
      for (const archive of archives) for (let offset = 0; offset < archive.bytes.length; offset += CHUNK_SIZE) {
        drain();
        while (window && sent - acknowledged >= window) acknowledge(await box.next());
        if (channel.bufferedAmount > MAX_BUFFERED) await waitFor(channel, 'bufferedamountlow', box, signal);
        drain();
        const bytes = archive.bytes.subarray(offset, Math.min(offset + CHUNK_SIZE, archive.bytes.length));
        send(channel, bytes);
        sent += bytes.length;
      }
      send(channel, {type: 'end'});
      stage = 'Could not complete the game upload.';
      // Receipts continue while the last queued bytes travel to the guest.
      for (;;) {
        const message = acknowledged === total ? 'Guest verification of the game files timed out.' : undefined;
        const data = await box.next(message), receipt = control(data);
        if (receipt.type === 'done') return;
        acknowledge(data);
      }
    }
    stage = 'Could not confirm the guest’s game files.';
    onUplink(null);
    const done = control(await box.next('The guest did not confirm their game files.'));
    if (done.type !== 'done') throw Error('Invalid game transfer confirmation.');
  } catch (error) { throw reportTransferFailure(channel, stage, error); }
  finally { onUplink(null); box.dispose(); }
}

export async function receivePreparedGame(channel, preparation, signal, onProgress = () => {}) {
  const box = inbox(channel, signal);
  let stage = 'Could not load the local game information.';
  let downloading = false, fileName, received = 0, total;
  try {
    await abortable(preparation.init(), signal);
    box.check();
    const fingerprint = preparation.manifest?.buildFingerprint;
    if (!fingerprint && preparation.error) throw Error(preparation.error);
    checkFingerprint(fingerprint);
    const ready = prepared(preparation) && preparation.fingerprint === fingerprint;
    stage = 'Could not open the download connection to the host.';
    onProgress('Opening the download connection…', null);
    await openChannel(channel, box, signal);
    stage = 'Could not start the game download.';
    onProgress('Requesting game files from the host…', null);
    const cached = preparation.cachedArchives || [];
    send(channel, {type: 'hello', fingerprint, ready, windowed: true, sliding:true,
      cached:cached.map(a => a.name)});
    const start = control(await box.next('The host did not start sending game files within ten minutes.'));
    if (start.type === 'skip') {
      if (!ready) throw Error('The host skipped game files that are needed.');
      send(channel, {type: 'done'});
      return;
    }
    if (start.type !== 'files' || !Array.isArray(start.files) || start.files.length > archiveNames.length ||
        new Set(start.files.map(f => f?.name)).size !== start.files.length ||
        start.files.some(file => !file || !archiveNames.includes(file.name) || !Number.isSafeInteger(file.size) || file.size <= 0 || file.size > MAX_ARCHIVE) ||
        archiveNames.some(name => !start.files.some(f => f.name === name) && !cached.some(a => a.name === name)))
      throw Error('Invalid prepared game file description.');
    total = start.files.reduce((sum, file) => sum + file.size, 0);
    const archives = start.files.map(file => ({name: file.name, bytes: new Uint8Array(file.size)}));
    if (start.ackWindow && start.ackWindow !== ACK_WINDOW) throw Error('Invalid game transfer window.');
    let acknowledged = 0, lastPercent = -1;
    downloading = true;
    for (const archive of archives) for (let offset = 0; offset < archive.bytes.length;) {
      fileName = archive.name;
      const data = await box.next();
      if (!(data instanceof ArrayBuffer) && !ArrayBuffer.isView(data)) { control(data); throw Error('Game transfer ended before all files arrived.'); }
      const bytes = data instanceof ArrayBuffer ? new Uint8Array(data) : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
      const expected = Math.min(CHUNK_SIZE, archive.bytes.length - offset);
      if (bytes.length !== expected) throw Error('Invalid game transfer chunk.');
      archive.bytes.set(bytes, offset); offset += bytes.length; received += bytes.length;
      if (start.ackWindow && received - acknowledged >= start.ackWindow) {
        send(channel, {type:'received', bytes:received});
        acknowledged = received;
      }
      const percent = Math.floor(received * 100 / total);
      if (percent !== lastPercent) { lastPercent = percent; onProgress(`Receiving game: ${percent}%`, percent); }
    }
    if (control(await box.next()).type !== 'end') throw Error('Invalid end of game transfer.');
    downloading = false;
    stage = 'Could not verify the downloaded game files.';
    if (start.sliding && received > acknowledged) send(channel, {type:'received',bytes:received});
    const complete = archiveNames.map(name => archives.find(a => a.name === name) || cached.find(a => a.name === name));
    validateArchives(complete);
    onProgress('Verifying the game files…', 100);
    await abortable(preparation.accept(complete, {signal}), signal);
    box.check();
    send(channel, {type: 'done'});
  } catch (error) {
    if (downloading) {
      const percent = total ? Math.floor(received * 100 / total) : 0;
      stage = fileName ? `Download stopped while receiving ${fileName} (${percent}% received).` : 'Could not finish the game download.';
    }
    throw reportTransferFailure(channel, stage, error);
  }
  finally { box.dispose(); }
}
