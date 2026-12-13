import test from 'node:test';
import assert from 'node:assert/strict';
import {servePreparedGame, receivePreparedGame} from './web/archive-channel.mjs';

const fingerprint = 'a'.repeat(64);
const names = ['sf64.o2r', 'starship.o2r', 'wolfen.o2r'];
const archives = () => names.map((name, index) => ({name, bytes: new Uint8Array(20000 + index).fill(index + 1)}));
class Channel extends EventTarget {
  constructor() { super(); this.readyState = 'open'; this.ordered = true; this.maxRetransmits = null; this.maxPacketLifeTime = null; this.bufferedAmount = 0; this.sent = []; }
  send(data) {
    if (this.readyState !== 'open') throw Error('closed');
    const copy = typeof data === 'string' ? data : new Uint8Array(data.buffer, data.byteOffset, data.byteLength).slice().buffer;
    this.sent.push(copy);
    this.bufferedAmount += typeof copy === 'string' ? copy.length : copy.byteLength;
    queueMicrotask(() => {
      this.bufferedAmount = 0;
      this.dispatchEvent(new Event('bufferedamountlow'));
      if (this.peer.readyState === 'open') { const event = new Event('message'); event.data = copy; this.peer.dispatchEvent(event); }
    });
  }
  close() { for (const channel of [this, this.peer]) if (channel.readyState !== 'closed') { channel.readyState = 'closed'; channel.dispatchEvent(new Event('close')); } }
}
function pair() { const a = new Channel(), b = new Channel(); a.peer = b; b.peer = a; return [a, b]; }
function host() { return {phase: 'ready', fingerprint, archives: archives()}; }
function guest(overrides = {}) { return {phase: 'selecting', manifest: {buildFingerprint: fingerprint}, archives: [], async init() {}, async accept(input, options) { this.received = input; this.options = options; }, ...overrides}; }

test('shares three archives and waits for verified acceptance', async () => {
  const [server, client] = pair(), source = host(), target = guest(), progress = [], controller = new AbortController();
  await Promise.all([servePreparedGame(server, source, controller.signal), receivePreparedGame(client, target, controller.signal, value => progress.push(value))]);
  assert.deepEqual(target.received, source.archives);
  assert.deepEqual(target.options, {signal: controller.signal, remember: false});
  assert.ok(progress.length > 0); assert.ok(progress.includes('Receiving game: 100%')); assert.equal(progress.at(-1), 'Verifying the game files…');
  assert.equal(new Set(progress).size, progress.length);
  assert.ok(server.sent.filter(value => value instanceof ArrayBuffer).every(value => value.byteLength <= 16384));
  assert.ok(client.sent.every(value => typeof value === 'string'), 'guest never sends file bytes');
});

test('matching prepared guest skips files', async () => {
  const [server, client] = pair(), target = guest({phase: 'ready', fingerprint, archives: archives(), async accept() { assert.fail('already ready'); }});
  await Promise.all([servePreparedGame(server, host()), receivePreparedGame(client, target)]);
  assert.ok(server.sent.every(value => typeof value === 'string'));
  assert.ok(client.sent.every(value => typeof value === 'string'));
});

test('different builds fail both peers without sending archives', async () => {
  const [server, client] = pair(), target = guest({manifest: {buildFingerprint: 'b'.repeat(64)}});
  const result = await Promise.allSettled([servePreparedGame(server, host()), receivePreparedGame(client, target)]);
  for (const item of result) { assert.equal(item.status, 'rejected'); assert.match(item.reason.message, /different game versions/); }
  assert.ok(server.sent.every(value => typeof value === 'string'));
});

test('abort stops a guest waiting for preparation', async () => {
  const [, client] = pair(), controller = new AbortController();
  const transfer = receivePreparedGame(client, guest({init: () => new Promise(() => {})}), controller.signal);
  controller.abort();
  await assert.rejects(transfer, {name: 'AbortError'});
});

test('closed connection rejects an incomplete transfer', async () => {
  const [server, client] = pair();
  const transfer = receivePreparedGame(client, guest());
  await new Promise(resolve => setImmediate(resolve));
  server.send(JSON.stringify({type: 'files', files: names.map(name => ({name, size: 20000}))}));
  server.send(new Uint8Array(16384));
  await new Promise(resolve => setImmediate(resolve));
  server.close();
  await assert.rejects(transfer, /closed before completion/);
});

test('rejects malformed chunk lengths', async () => {
  const [server, client] = pair();
  const transfer = receivePreparedGame(client, guest());
  await new Promise(resolve => setImmediate(resolve));
  server.send(JSON.stringify({type: 'files', files: names.map(name => ({name, size: 20000}))}));
  server.send(new Uint8Array(3));
  await assert.rejects(transfer, /Invalid game transfer chunk/);
});

test('guest cancellation tells the waiting host', async () => {
  const [server, client] = pair(), controller = new AbortController();
  let begin;
  const accepting = new Promise(resolve => { begin = resolve; });
  const target = guest({async accept() { begin(); await new Promise(() => {}); }});
  const serving = servePreparedGame(server, host());
  const receiving = receivePreparedGame(client, target, controller.signal);
  await accepting;
  controller.abort();
  await assert.rejects(receiving, {name: 'AbortError'});
  await assert.rejects(serving, /Game transfer cancelled/);
});

test('rejects oversized archive metadata before accepting files', async () => {
  const [server, client] = pair(), target = guest();
  const transfer = receivePreparedGame(client, target);
  await new Promise(resolve => setImmediate(resolve));
  server.send(JSON.stringify({type: 'files', files: names.map(name => ({name, size: 64 * 1024 * 1024 + 1}))}));
  await assert.rejects(transfer, /Invalid prepared game file description/);
  assert.equal(target.received, undefined);
});

test('transfers large files with backpressure after connecting', async () => {
  const [server, client] = pair(), source = host(), target = guest();
  source.archives[0].bytes = new Uint8Array(2 * 1024 * 1024 + 3).fill(42);
  server.readyState = client.readyState = 'connecting';
  const serving = servePreparedGame(server, source);
  const receiving = receivePreparedGame(client, target);
  server.readyState = client.readyState = 'open';
  server.dispatchEvent(new Event('open')); client.dispatchEvent(new Event('open'));
  await Promise.all([serving, receiving]);
  assert.deepEqual(target.received, source.archives);
});

test('shares archives owned by the parent page when the Lounge is embedded', async () => {
  const {runInNewContext} = await import('node:vm');
  const [server, client] = pair(), source = host(), target = guest();
  for (const file of source.archives) file.bytes = runInNewContext('Uint8Array.from(bytes)', {bytes:file.bytes});
  await Promise.all([servePreparedGame(server, source), receivePreparedGame(client, target)]);
  assert.deepEqual(target.received.map(a => [...a.bytes]), archives().map(a => [...a.bytes]));
});

test('a slowly draining sender can take longer than the idle timeout', async t => {
  t.mock.timers.enable({apis:['Date', 'setTimeout']});
  const [server, client] = pair(), source = host();
  source.archives[0].bytes = new Uint8Array(2 * 1024 * 1024);
  const sent = [];
  let congested = true;
  server.send = data => {
    if (typeof data === 'string') sent.push(JSON.parse(data).type);
    else if (congested) server.bufferedAmount += data.byteLength;
  };
  const sending = servePreparedGame(server, source);
  client.send(JSON.stringify({type:'hello', ready:false, fingerprint}));
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(server.bufferedAmount > server.bufferedAmountLowThreshold);
  server.bufferedAmount -= 16 * 1024;
  t.mock.timers.tick(10 * 60 * 1000);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(sent, ['files']);
  congested = false;
  server.bufferedAmount = 0;
  t.mock.timers.tick(1000);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(sent, ['files', 'end']);
  client.send(JSON.stringify({type:'done'}));
  await sending;
});

test('the host waits for the receiver to acknowledge each advertised window', async () => {
  const [server, client] = pair(), source = host(), target = guest(), pending = [];
  source.archives[0].bytes = new Uint8Array(1024 * 1024);
  const send = client.send.bind(client);
  client.send = message => {
    if (typeof message === 'string' && JSON.parse(message).type === 'received') pending.push(message);
    else send(message);
  };
  const transfer = Promise.all([servePreparedGame(server, source), receivePreparedGame(client, target)]);
  let ack = 0;
  for (;;) {
    await new Promise(resolve => setImmediate(resolve));
    if (!pending.length) break;
    const receipt = pending.shift();
    const bytes = server.sent.filter(data => data instanceof ArrayBuffer).reduce((n, data) => n + data.byteLength, 0);
    assert.equal(bytes, JSON.parse(receipt).bytes);
    assert.ok(bytes - ack <= 128 * 1024 + 16 * 1024);
    ack = bytes;
    send(receipt);
  }
  await transfer;
  assert.ok(ack >= source.archives[0].bytes.length);
});

test('successful transfer stages each start a new ten-minute window', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const [server, client] = pair(), controller = new AbortController();
  t.after(() => controller.abort());
  const loading = Promise.withResolvers();
  const verifying = Promise.withResolvers();
  const verificationStarted = Promise.withResolvers();
  const target = guest({
    init: () => loading.promise,
    async accept(input) {
      verificationStarted.resolve();
      await verifying.promise;
      this.received = input;
    }
  });
  let hostFinished = false;
  const sending = servePreparedGame(server, host(), controller.signal);
  sending.then(() => { hostFinished = true; }, () => { hostFinished = true; });
  const receiving = receivePreparedGame(client, target, controller.signal);
  const complete = Promise.all([sending, receiving]);
  complete.catch(() => {});
  await new Promise(resolve => setImmediate(resolve));

  t.mock.timers.tick(9 * 60 * 1000);
  assert.equal(hostFinished, false);
  loading.resolve();
  await Promise.race([verificationStarted.promise, complete]);
  await new Promise(resolve => setImmediate(resolve));

  t.mock.timers.tick(9 * 60 * 1000);
  assert.equal(hostFinished, false);
  verifying.resolve();
  await complete;
  assert.equal(target.received.length, 3);
});

test('a stalled game transfer reports the wait stage', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const [server] = pair();
  const sending = servePreparedGame(server, host());
  const rejected = assert.rejects(sending, /guest did not start receiving game files within ten minutes/);
  await new Promise(resolve => setImmediate(resolve));
  t.mock.timers.tick(10 * 60 * 1000);
  await rejected;
});
