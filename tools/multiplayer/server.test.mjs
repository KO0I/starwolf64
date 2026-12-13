import {createHash} from "node:crypto";
import {once} from "node:events";
import {connect, createServer} from "node:net";
import test from "node:test";
import {mkdtemp,writeFile,rm,symlink,mkdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
import { createLoungeIngress, createSignalingServer, createTurnForwarder } from "./server.mjs";

test("a host socket forwards to its TURN backend with a non-loopback source address", async t => {
  const directory = await mkdtemp(join(tmpdir(), "lounge-turn-socket-"));
  const relay = createServer(socket => socket.end(socket.remoteAddress));
  await new Promise(resolve => relay.listen(0, "127.0.0.1", resolve));
  const proxy = createTurnForwarder(relay.address().port, "127.0.0.2");
  const path = join(directory, "turn.sock");
  await new Promise(resolve => proxy.listen(path, resolve));
  t.after(async () => {
    await Promise.all([relay, proxy].map(server => new Promise(resolve => server.close(resolve))));
    await rm(directory, {recursive:true, force:true});
  });
  const result = await new Promise((resolve, reject) => {
    const socket = connect(path);
    let response = "";
    socket.setEncoding("utf8");
    socket.on("data", chunk => { response += chunk; });
    socket.once("error", reject);
    socket.once("end", () => resolve(response));
  });
  assert.equal(result, "127.0.0.2");
});

test("a shared ingress routes HTTP and fragmented TURN requests", {timeout:10000}, async t => {
  const lounge = await fixture(t);
  let sourceAddress;
  const relay = createServer(socket => {
    sourceAddress = socket.remoteAddress;
    socket.pipe(socket);
  });
  relay.listen(0, "127.0.0.1");
  await once(relay, "listening");
  t.after(() => relay.close());
  const ingress = createLoungeIngress(lounge.server.address().port, relay.address().port, "127.0.0.2");
  ingress.listen(0, "127.0.0.1");
  await once(ingress, "listening");
  t.after(() => ingress.close());
  const port = ingress.address().port;

  const response = await fetch(`http://127.0.0.1:${port}/api/config`, {headers:{connection:"close"}});
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), (await lounge.request("/api/config")).body);

  const socket = connect(port, "127.0.0.1");
  t.after(() => socket.destroy());
  await once(socket, "connect");
  const request = Buffer.from("000300002112a44265666768696a6b6c6d6e6f70", "hex");
  socket.write(request.subarray(0, 2));
  await delay(20);
  socket.write(request.subarray(2));
  const echoed = Buffer.alloc(request.length);
  let received = 0;
  for await (const bytes of socket) {
    received += bytes.copy(echoed, received);
    if (received >= request.length) break;
  }
  assert.deepEqual(echoed, request);
  assert.equal(sourceAddress, "127.0.0.2");
});

async function fixture(t, options = {}) {
  const instance = createSignalingServer({ graceMs: 30000, ...options });
  await new Promise((resolve, reject) => {
    instance.server.once("error", reject);
    instance.server.listen(0, "127.0.0.1", resolve);
  });
  const base = `http://127.0.0.1:${instance.server.address().port}`;
  t.after(() => instance.close());
  async function request(path, body, headers = {}) {
    const r = await fetch(base + path, body === undefined ? { headers } : {
      method: "POST", headers: { "content-type": "application/json", ...headers },
      body: typeof body === "string" ? body : JSON.stringify(body),
    });
    return { status: r.status, body: await r.json(), headers: r.headers };
  }
  async function make(name = "Host") { return (await request("/api/rooms", { name })).body; }
  async function join(h, name = "Guest") { return (await request(`/api/rooms/${h.room}/join`, { name })).body; }
  async function signal(sender, target, data) {
    return request(`/api/rooms/${sender.room}/signal`, { peer: sender.peer, token: sender.token, to: target.peer, data });
  }
  async function leave(p) { return request(`/api/rooms/${p.room}/leave`, { peer: p.peer, token: p.token }); }
  async function events(p) {
    const controller = new AbortController();
    const response = await fetch(`${base}/api/rooms/${p.room}/events?peer=${p.peer}&token=${p.token}`, { signal: controller.signal });
    assert.equal(response.status, 200);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    async function next() {
      while (!buffer.includes("\n\n")) {
        const { value, done } = await reader.read();
        if (done) throw new Error("event stream closed");
        buffer += decoder.decode(value, { stream: true });
      }
      const index = buffer.indexOf("\n\n");
      const block = buffer.slice(0, index);
      buffer = buffer.slice(index + 2);
      const type = /^event: (.+)$/m.exec(block)?.[1];
      if (!type) return next();
      return { type, data: JSON.parse(/^data: (.+)$/m.exec(block)[1]) };
    }
    return { next, close: () => controller.abort() };
  }
  return { ...instance, base, request, make, join, signal, leave, events };
}

test("creation, limits, slot reuse and credentials", { timeout: 10000 }, async t => {
  const f = await fixture(t, { roomLimit: 1 });
  const host = await f.make();
  assert.match(host.room, /^[A-Z0-9]+$/);
  assert.equal(host.slot, 0);
  assert.equal(host.role, "host");
  assert.equal((await f.request("/api/rooms", { name: "other" })).status, 429);
  const guests = [];
  for (let i = 0; i < 7; i++) guests.push(await f.join(host, `Guest ${i}`));
  assert.deepEqual(guests.map(p => p.slot), [1, 2, 3, 4, 5, 6, 7]);
  assert.equal((await f.request(`/api/rooms/${host.room}/join`, { name: "full" })).status, 403);
  assert.equal(new Set([host, ...guests].map(p => p.peer)).size, 8);
  assert.equal(JSON.stringify(guests[6].peers).includes(host.token), false);
  assert.equal((await f.leave(guests[2])).status, 200);
  const replacement = await f.join(host, "replacement");
  assert.equal(replacement.slot, 3);
  assert.equal((await f.leave(guests[2])).status, 403);
  assert.equal((await f.request(`/api/rooms/${host.room}/leave`, { peer: host.peer, token: "wrong" })).status, 403);
});

test("only valid signaling reaches the intended peer and queued signals flush", { timeout: 10000 }, async t => {
  const f = await fixture(t);
  const host = await f.make();
  const a = await f.join(host, "A");
  const b = await f.join(host, "B");
  assert.equal((await f.signal(host, a, { type: "offer", sdp: "offer" })).status, 200);
  const ae = await f.events(a);
  t.after(ae.close);
  const initial = await ae.next();
  assert.equal(initial.type, "roster");
  assert.equal(JSON.stringify(initial).includes(host.token), false);
  assert.deepEqual(await ae.next(), { type: "signal", data: { from: host.peer, data: { type: "offer", sdp: "offer" } } });
  const he = await f.events(host);
  t.after(he.close);
  assert.equal((await he.next()).type, "roster");
  assert.equal((await f.signal(a, host, { type: "answer", sdp: "answer" })).status, 200);
  assert.deepEqual((await he.next()).data, { from: a.peer, data: { type: "answer", sdp: "answer" } });
  assert.equal((await f.signal(a, host, { type: "ice", candidate: null })).status, 200);
  assert.equal((await he.next()).data.data.candidate, null);
  assert.equal((await f.signal(a, b, { type: "offer", sdp: "x" })).status, 400);
  for (const bad of [{ type: "input", seq: 1 }, { type: "offer", sdp: "x", game: 42 }, { type: "ice", candidate: { candidate: "x", game: 42 } }, { type: "ice" }, null]) {
    assert.equal((await f.signal(host, b, bad)).status, 400);
  }
  assert.equal((await f.signal({ ...host, token: "bad" }, a, { type: "offer", sdp: "x" })).status, 403);
});

test("bounded queue and request validation", { timeout: 10000 }, async t => {
  const f = await fixture(t);
  assert.equal((await f.request("/api/rooms", "{bad")).status, 400);
  assert.equal((await f.request("/api/rooms", JSON.stringify({ name: "a".repeat(70000) }))).status, 413);
  assert.equal((await f.request("/api/rooms", { name: "x".repeat(33) })).status, 400);
  const host = await f.make();
  const guest = await f.join(host);
  for (let i = 0; i < 64; i++) assert.equal((await f.signal(host, guest, { type: "ice", candidate: null })).status, 200);
  assert.equal((await f.signal(host, guest, { type: "ice", candidate: null })).status, 429);
});

test("disconnected guest is removed after grace and host disconnect promotes the remaining guest", { timeout: 10000 }, async t => {
  const f = await fixture(t, { graceMs: 200 });
  const host = await f.make();
  const he = await f.events(host);
  t.after(he.close);
  await he.next();
  const guest = await f.join(host);
  assert.equal((await he.next()).data.peers.length, 2);
  const ge = await f.events(guest);
  t.after(ge.close);
  await ge.next();
  ge.close();
  assert.equal((await he.next()).data.peers.length, 1);
  assert.equal((await f.leave(guest)).status, 403);
  const guest2 = await f.join(host, "second");
  await he.next();
  const g2e = await f.events(guest2);
  t.after(g2e.close);
  await g2e.next();
  he.close();
  const next = await g2e.next();
  assert.equal(next.type, "roster");
  assert.deepEqual(next.data.peers.map(p => [p.peer, p.slot, p.role]), [[guest2.peer, 0, "host"]]);
  assert.equal((await f.leave(guest2)).status, 200);
  assert.equal((await f.request(`/api/rooms/${host.room}/join`, {name:"Late"})).status, 404);
});

test("reconnect before grace retains participant and explicit host leave promotes it", { timeout: 10000 }, async t => {
  const f = await fixture(t, { graceMs: 500 });
  const host = await f.make();
  const he = await f.events(host);
  t.after(he.close);
  await he.next();
  const guest = await f.join(host);
  await he.next();
  const first = await f.events(guest);
  await first.next();
  first.close();
  const second = await f.events(guest);
  t.after(second.close);
  await second.next();
  await delay(650);
  assert.equal((await f.signal(guest, host, { type: "ice", candidate: null })).status, 200);
  await he.next();
  assert.equal((await f.leave(host)).status, 200);
  const next = await second.next();
  assert.equal(next.type, "roster");
  assert.deepEqual(next.data.peers.map(p => [p.peer, p.slot, p.role]), [[guest.peer, 0, "host"]]);
  assert.equal((await f.leave(guest)).status, 200);
  assert.equal((await f.request(`/api/rooms/${host.room}/join`, {name:"Late"})).status, 404);
});

test("polling host expires and the oldest guest inherits slot zero and host authority", async t => {
  const f = await fixture(t, {pollGraceMs:250});
  const host = (await f.request('/api/rooms', {name:'Host',polling:true})).body;
  const departed = await f.join(host, 'Departed');
  const next = await f.join(host, 'Successor');
  await f.leave(departed);
  const replacement = await f.join(host, 'Replacement');
  assert.ok(replacement.slot < next.slot);
  await delay(350);
  const info = await f.join(host, 'Newcomer');
  assert.deepEqual(info.peers.filter(p => p.role === 'host').map(p => [p.peer,p.slot]), [[next.peer,0]]);
  assert.equal((await f.leave(host)).status,403);
  const kick = await f.request(`/api/rooms/${host.room}/kick`, {peer:next.peer,token:next.token,target:info.peer});
  assert.equal(kick.status,200);
  await f.leave(next);
  const another = await f.join(host, 'Last');
  assert.equal(another.peers.find(p => p.role === 'host').peer,replacement.peer);
  await f.leave(replacement);
  await f.leave(another);
  assert.equal((await f.request(`/api/rooms/${host.room}/join`, {name:'Late'})).status,404);
});

test("origin policy, static allowlist and shutdown", { timeout: 10000 }, async t => {
  const f = await fixture(t, { allowedOrigins: ["https://example.test"] });
  assert.equal((await f.request("/api/rooms", { name: "x" }, { origin: "https://evil.test" })).status, 403);
  assert.equal((await f.request("/api/rooms", { name: "x" }, { origin: f.base })).status, 200);
  assert.equal((await f.request("/api/rooms", { name: "x" }, { origin: "https://example.test" })).status, 200);
  const page = await fetch(f.base + "/");
  assert.equal(page.status, 200);
  assert.equal(page.headers.get("cross-origin-opener-policy"), "same-origin");
  assert.equal(page.headers.get("cross-origin-embedder-policy"), "require-corp");
  assert.equal(page.headers.get("access-control-allow-origin"), null);
  for (const path of ["/package.json", "/assets/ship.png", "/server.mjs"]) assert.equal((await fetch(f.base + path)).status, 404);
  const host = await f.make();
  const stream = await f.events(host);
  await stream.next();
  await f.close();
  assert.equal(f.server.listening, false);
  stream.close();
});

test("peers that never open an event stream expire", { timeout: 10000 }, async t => {
  const f = await fixture(t, { graceMs: 200, roomLimit: 1 });
  const abandoned = await f.make();
  await delay(300);
  assert.equal((await f.leave(abandoned)).status, 404);
  const host = await f.make();
  const he = await f.events(host);
  t.after(he.close);
  await he.next();
  const guest = await f.join(host);
  assert.equal((await he.next()).data.peers.length, 2);
  assert.equal((await he.next()).data.peers.length, 1);
  assert.equal((await f.leave(guest)).status, 403);
});

test("authenticated name updates reach the roster and validate input",async t=>{
  const f=await fixture(t);const host=await f.make();const guest=await f.join(host);
  const events=await f.events(host);t.after(events.close);await events.next();
  const path=`/api/rooms/${host.room}/name`;
  assert.equal((await f.request(path,{peer:guest.peer,token:"wrong",name:"Krystal"})).status,403);
  assert.equal((await f.request(path,{peer:guest.peer,token:guest.token,name:""})).status,400);
  assert.equal((await f.request(path,{peer:guest.peer,token:guest.token,name:"a".repeat(33)})).status,400);
  assert.equal((await f.request(path,{peer:guest.peer,token:guest.token,name:"Krystal"})).status,200);
  assert.equal((await events.next()).data.peers.find(p=>p.peer===guest.peer).name,"Krystal");
});


async function writeSite(root, files, extra={}) {
  const metadata={};
  for(const [name,body] of Object.entries(files)) {
    await mkdir(join(root,name,'..'),{recursive:true});
    await writeFile(join(root,name),body);
    metadata[name]={size:Buffer.byteLength(body),sha256:createHash('sha256').update(body).digest('hex')};
  }
  const audit=JSON.stringify({format:'starwolf64-publication-v1',policy:'byorom',mod:{status:'pass'},files:structuredClone(metadata)});
  await writeFile(join(root,'asset-audit.json'),audit);
  metadata['asset-audit.json']={size:Buffer.byteLength(audit),sha256:createHash('sha256').update(audit).digest('hex')};
  const manifest={format:'starwolf64-wasm-site-v1',
    publication:{format:'starwolf64-publication-v1',policy:'byorom',audit:'asset-audit.json',sha256:metadata['asset-audit.json'].sha256},
    files:metadata,download:Object.keys(metadata),...extra};
  await writeFile(join(root,'site.json'),JSON.stringify(manifest));
  await writeFile(join(root,'prepared-assets.json'),'{"prepared":false}');
  return manifest;
}
test("archive and extracted-preview routes are always unavailable",async t=>{
  const f=await fixture(t,{gameDir:'/missing-private-runtime',gameAssets:'/missing-private-assets'});
  await f.prepare();
  const descriptor=await f.request('/api/game');
  assert.equal(descriptor.body.available,false);
  assert.equal(Object.hasOwn(descriptor.body,'assets'),false);
  for(const path of ['/game-assets/sf64.o2r','/game-assets/wolfen.o2r','/game/Starship.data',
    '/portraits/fox_original.png','/portraits/panther.png','/multiplayer/portraits/wolf.png',
    '/ship-wireframes.json','/multiplayer/ship-wireframes.json']) {
    assert.equal((await fetch(f.base+path)).status,404,path);
  }
});
test("audited snapshot serves the builder and canonical multiplayer while retaining signaling",async t=>{
  const root=await mkdtemp(join(tmpdir(),'sargasso-public-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  await writeSite(root,{'index.html':'<title>Bring your own ROM</title>',
    'multiplayer/index.html':'<title>SARGASSO LOUNGE</title>','multiplayer/app.mjs':'export const audited=true;'});
  await writeFile(join(root,'private.txt'),'must not be served');
  const f=await fixture(t,{siteDir:root});await f.prepare();
  assert.match(await (await fetch(f.base+'/')).text(),/Bring your own ROM/);
  const lobby=await fetch(f.base+'/multiplayer/');
  assert.equal(lobby.status,200);
  assert.match(await lobby.text(),/SARGASSO LOUNGE/);
  assert.equal(lobby.headers.get('cross-origin-embedder-policy'),'require-corp');
  assert.equal((await fetch(f.base+'/multiplayer')).url,f.base+'/multiplayer/');
  await writeFile(join(root,'multiplayer/app.mjs'),'changed after startup');
  assert.equal(await (await fetch(f.base+'/multiplayer/app.mjs')).text(),'export const audited=true;');
  assert.equal((await fetch(f.base+'/private.txt')).status,404);
  assert.equal((await fetch(f.base+'/multiplayer/setup-controls.mjs')).status,404);
  const host=await f.make();assert.equal((await f.join(host)).role,'guest');
});
test("unaudited or prepared sites cannot be hosted",async t=>{
  for(const kind of ['unaudited','prepared']){
    const root=await mkdtemp(join(tmpdir(),'sargasso-reject-'));
    t.after(()=>rm(root,{recursive:true,force:true}));
    await writeSite(root,{'index.html':'safe'},kind==='unaudited'?{publication:null}:{});
    if(kind==='prepared')await writeFile(join(root,'prepared-assets.json'),'{"prepared":true}');
    const f=await fixture(t,{siteDir:root});
    await assert.rejects(f.prepare(),kind==='prepared'?/Prepared game/:/publication audit/);
  }
});
test("ROM archives and unaudited image or geometry files cannot enter the snapshot",async t=>{
  for(const name of ['sf64.o2r','renamed.z64','portraits/fox.png','multiplayer/ship-wireframes.json','model.glb']){
    const root=await mkdtemp(join(tmpdir(),'sargasso-original-'));
    t.after(()=>rm(root,{recursive:true,force:true}));
    await writeSite(root,{'index.html':'safe',[name]:'original asset'});
    const f=await fixture(t,{siteDir:root});await assert.rejects(f.prepare(),/asset path/);
  }
});
test("changed public files fail verification before the service is prepared",async t=>{
  const root=await mkdtemp(join(tmpdir(),'sargasso-hash-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  await writeSite(root,{'index.html':'safe'});
  await writeFile(join(root,'index.html'),'unreviewed change');
  const f=await fixture(t,{siteDir:root});await assert.rejects(f.prepare(),/verification/);
});
test("site manifest cannot expose a file outside its directory",async t=>{
  const root=await mkdtemp(join(tmpdir(),'sargasso-containment-')), outside=await mkdtemp(join(tmpdir(),'sargasso-outside-'));
  t.after(()=>Promise.all([rm(root,{recursive:true,force:true}),rm(outside,{recursive:true,force:true})]));
  await writeSite(root,{'index.html':'safe'});
  await rm(join(root,'index.html'));
  await writeFile(join(outside,'secret.txt'),'secret');
  await symlink(join(outside,'secret.txt'),join(root,'index.html'));
  const f=await fixture(t,{siteDir:root});await assert.rejects(f.prepare(),/escapes/);
});

test("a publication flag cannot substitute for a content-bound audit receipt",async t=>{
  const root=await mkdtemp(join(tmpdir(),'sargasso-audit-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  await writeSite(root,{'index.html':'safe'});
  await writeFile(join(root,'asset-audit.json'),'{"policy":"byorom"}');
  const f=await fixture(t,{siteDir:root});await assert.rejects(f.prepare(),/receipt failed verification/);
});

test("room membership survives preparation and each pilot reports their own readiness", async t => {
  const f = await fixture(t);
  const host = (await f.request("/api/rooms", {name: "Host", prepared: false})).body;
  const hostEvents = await f.events(host);
  t.after(() => hostEvents.close());
  await hostEvents.next();
  const guest = (await f.request(`/api/rooms/${host.room}/join`, {name: "Guest", prepared: false})).body;
  assert.deepEqual((await hostEvents.next()).data.peers.map(p => p.prepared), [false, false]);
  const path = `/api/rooms/${host.room}/prepared`;
  assert.equal((await f.request(path, {peer: host.peer, token: guest.token})).status, 403);
  for (const p of [guest, host]) {
    assert.equal((await f.request(path, {peer: p.peer, token: p.token})).status, 200);
    assert.deepEqual((await hostEvents.next()).data.peers.map(p => p.prepared), [p === host, true]);
  }
});

test("a waiting guest sees extraction progress before connecting to the host", async t => {
  const f = await fixture(t);
  const host = (await f.request('/api/rooms', {name:'Host', prepared:false})).body;
  const guest = (await f.request(`/api/rooms/${host.room}/join`, {name:'Guest', prepared:false})).body;
  const events = await f.events(guest);
  t.after(events.close);
  const update = (player, activity, percent) => f.request(`/api/rooms/${host.room}/activity`, {peer:player.peer, token:player.token, activity, percent});
  assert.deepEqual((await events.next()).data.peers.map(p => p.activity), ['logging-in', 'logging-in']);
  assert.equal((await update(host, 'hacking', 37)).status, 200);
  const progress = (await events.next()).data.peers[0];
  assert.equal(progress.activity, 'hacking');
  assert.equal(progress.percent, 37);
  assert.equal((await update(guest, 'hacking', 12)).status, 400);
  assert.equal((await update(guest, 'synchronizing', 105)).status, 400);
  assert.equal((await update(guest, 'synchronizing', 82)).status, 200);
  assert.equal((await events.next()).data.peers[1].percent, 82);
  await f.request(`/api/rooms/${host.room}/prepared`, {peer:guest.peer, token:guest.token});
  assert.equal((await events.next()).data.peers[1].activity, 'ready');
  await update(guest, 'synchronizing', 90);
  const newcomer = await f.join(host);
  assert.equal(newcomer.peers[1].activity, 'ready');
});

test('polling keeps signals until the receiving browser acknowledges them', async t => {
  const f = await fixture(t);
  const host = (await f.request('/api/rooms', {name:'Host', polling:true})).body;
  const guest = (await f.request(`/api/rooms/${host.room}/join`, {name:'Guest', polling:true})).body;
  const poll = ack => f.request(`/api/rooms/${host.room}/poll`, {peer:guest.peer, token:guest.token, ack});
  await f.signal(host, guest, {type:'offer', sdp:'test'});
  const first = await poll(0);
  assert.equal(first.body.signals[0].from, host.peer);
  assert.deepEqual((await poll(0)).body.signals, first.body.signals);
  assert.deepEqual((await poll(first.body.signals[0].id)).body.signals, []);
});

test("the roster distinguishes an explicit leave from a timeout", async t => {
  const f = await fixture(t, {graceMs: 250});
  const host = (await f.request("/api/rooms", {name: "Host", polling: true})).body;
  const poll = uplink => f.request(`/api/rooms/${host.room}/poll`, {peer: host.peer, token: host.token, ack: 0, uplink});
  const leaver = await f.join(host, "Leaver");
  await f.leave(leaver);
  assert.deepEqual((await poll(null)).body.failures, []);
  const guest = await f.join(host, "Wingmate");
  await delay(350);
  const {peers, failures} = (await poll(315000)).body;
  assert.deepEqual(peers.map(p => p.name), ["Host"]);
  assert.equal(peers[0].uplink, 315000);
  assert.deepEqual(failures, [{peer: guest.peer, slot: guest.slot, role: "guest", name: "Wingmate", failure: "Lounge connection timed out"}]);
  await f.join(host, "Replacement");
  const replacement = (await poll(null)).body;
  assert.deepEqual(replacement.failures, []);
  assert.equal(replacement.peers[0].uplink, null);
});

test("a guest failure preserves the stage reported to the host", async t => {
  const f = await fixture(t);
  const host = (await f.request("/api/rooms", {name:"Host", polling:true})).body;
  const guest = (await f.request(`/api/rooms/${host.room}/join`, {name:"Guest", polling:true})).body;
  const failure = "Guest verification of the game files timed out.";
  await f.request(`/api/rooms/${host.room}/leave`, {peer:guest.peer, token:guest.token, failed:true, failure});
  const {body} = await f.request(`/api/rooms/${host.room}/poll`, {peer:host.peer, token:host.token, ack:0});
  assert.deepEqual(body.failures, [{peer:guest.peer, slot:guest.slot, role:"guest", name:"Guest", failure}]);
});

test("only the host can remove a guest, and the guest loses their room credentials", async t => {
  const f = await fixture(t, {maxPeers:3});
  const host = (await f.request("/api/rooms", {name:"Host", polling:true})).body;
  const join = name => f.request(`/api/rooms/${host.room}/join`, {name, polling:true}).then(result => result.body);
  const guest = await join("Krystal");
  const other = await join("Wolf");
  const kick = (sender, target) => f.request(`/api/rooms/${host.room}/kick`, {peer:sender.peer, token:sender.token, target});
  const poll = sender => f.request(`/api/rooms/${host.room}/poll`, {peer:sender.peer, token:sender.token, ack:0});
  assert.equal((await kick(other, guest.peer)).status, 403);
  assert.equal((await kick({...host, token:guest.token}, guest.peer)).status, 403);
  assert.equal((await kick(host, host.peer)).status, 404);
  assert.equal((await kick(host, guest.peer)).status, 200);
  assert.deepEqual((await poll(other)).body.peers.map(peer => peer.peer), [host.peer, other.peer]);
  assert.deepEqual((await poll(host)).body.failures, []);
  assert.deepEqual((await poll(guest)).body, {error:"The host removed you from the room."});
  assert.equal((await poll({...guest, token:other.token})).status, 403);
  assert.equal((await f.signal(guest, host, {type:"offer", sdp:"stale"})).status, 403);
  assert.equal((await join("Replacement")).slot, guest.slot);
});

test("guests can distinguish host preparation failure and readiness can recover on a poll", async t => {
  const f = await fixture(t);
  const host = (await f.request("/api/rooms", {name:"Host", prepared:false, polling:true})).body;
  const room = `/api/rooms/${host.room}`;
  const guest = (await f.request(room + "/join", {name:"Guest", prepared:false, polling:true})).body;
  const activity = (peer, value, percent) => f.request(room + "/activity", {
    peer:peer.peer, token:peer.token, activity:value, percent
  });
  const poll = (peer, prepared) => f.request(room + "/poll", {peer:peer.peer, token:peer.token, ack:0, prepared});
  assert.equal((await activity(guest, "preparation-failed", null)).status, 400);
  assert.equal((await activity(host, "preparation-failed", null)).status, 200);
  assert.equal((await poll(guest)).body.peers[0].activity, "preparation-failed");
  assert.equal((await activity(host, "hacking", 100)).status, 200);
  assert.equal((await poll(guest)).body.peers[0].percent, 100);
  assert.equal((await poll(host, true)).body.peers[0].prepared, true);
  const [ready, waiting] = (await poll(guest)).body.peers;
  assert.equal(ready.activity, "ready");
  assert.equal(ready.percent, null);
  assert.equal(waiting.prepared, false);
});

test("authenticated peer diagnostics log only connection states and numeric error codes", async t => {
  const entries = [];
  const f = await fixture(t, {onPeerDiagnostic: entry => entries.push(entry)});
  const host = await f.make();
  const guest = await f.join(host, "Private player name");
  const diagnostic = (p, token = p.token) => f.request(`/api/rooms/${host.room}/peer-diagnostic`, {
    peer:p.peer, token, target:host.peer, reference:"4cc867ba", outcome:"failed", code:"RTC_ICE_GATHERING_FAILED", elapsedMs:1462, relayOnly:true,
    connection:"failed", ice:"failed", gathering:"complete", dtls:"unexpected value",
    relayCandidate:false, remoteDescription:true, iceCodes:[701, 401, "address", 65535],
    ip:"192.0.2.10", sdp:"private description", percent:0
  });
  assert.equal((await diagnostic(guest, host.token)).status, 403);
  assert.equal((await diagnostic(host)).status, 400);
  assert.equal((await diagnostic(guest)).status, 200);
  assert.match(entries[0].room, /^[a-f0-9]{12}$/);
  assert.deepEqual({...entries[0], room:undefined}, {
    event:"lounge.webrtc", room:undefined, side:"guest", slot:guest.slot, targetSlot:0,
    reference:"4cc867ba", outcome:"failed", code:"RTC_ICE_GATHERING_FAILED", elapsedMs:1462, relayOnly:true, connection:"failed", ice:"failed",
    gathering:"complete", relayCandidate:false, remoteDescription:true, percent:0, iceCodes:[701,401]
  });
  for (let i=1; i<24; i++) assert.equal((await diagnostic(guest)).status, 200);
  assert.equal((await diagnostic(guest)).status, 429);
  assert.equal(entries.length, 24);
});

test("the Lounge password gates pages, assets, relay credentials and room operations", async t => {
  const {base, request} = await fixture(t, {passphrase:"Don’t skip testing"});
  for (const path of ["/", "/multiplayer/", "/multiplayer/app.mjs", "/site.json", "/api/config"]) {
    assert.equal((await fetch(base + path)).status, 401);
  }
  assert.equal((await request("/api/rooms", {name:"Host"})).status, 401);
  const page = base + "/multiplayer/?room=ABC";
  const login = password => fetch(page, {method:"POST", redirect:"manual",
    headers:{accept:"text/html"}, body:new URLSearchParams({password})});
  const denied = await login("incorrect");
  assert.equal(denied.status, 401);
  assert.equal(denied.headers.get("set-cookie"), null);
  assert.match(await denied.text(), /didn’t match/);
  const allowed = await login("Dont skip testing");
  assert.equal(allowed.status, 303);
  assert.equal(allowed.headers.get("location"), "?room=ABC");
  assert.equal(allowed.headers.get("set-cookie"), null);
  assert.equal((await request("/api/config")).status, 200);
  assert.equal((await request("/api/rooms", {name:"Host"})).status, 200);
});

test("Funnel address grants survive restart and expire fourteen days after sign-in", async t => {
  const directory = await mkdtemp(join(tmpdir(), "lounge-address-"));
  t.after(() => rm(directory, {recursive:true, force:true}));
  t.mock.timers.enable({apis:["Date"], now:Date.now()});
  async function launch() {
    const instance = await fixture(t, {passphrase:"Don’t skip testing", addressFile:join(directory,"access.db"), requireFunnelAddress:true});
    const ingress = createLoungeIngress(instance.server.address().port, 0, undefined, instance.server);
    ingress.listen(0, "127.0.0.1");
    await once(ingress, "listening");
    t.after(() => ingress.close());
    assert.equal((await instance.request("/api/config")).status,403);
    return async (address, password) => {
      const socket = connect(ingress.address().port,"127.0.0.1");
      const body = password ? new URLSearchParams({password}).toString() : "";
      const head = password ? "POST /multiplayer/" : "GET /api/config";
      socket.write("PROXY TCP4 " + address + " 192.0.2.99 12345 443\r\n");
      socket.write(head + " HTTP/1.1\r\nHost: localhost\r\nAccept: text/html\r\nConnection: close\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: " + body.length + "\r\n\r\n" + body);
      let response = "";
      for await (const part of socket) response += part;
      return Number(response.split(" ")[1]);
    };
  }
  const first = await launch();
  assert.equal(await first("192.0.2.1", "Don't skip testing"),303);
  const restarted = await launch();
  assert.equal(await restarted("192.0.2.2"),401);
  t.mock.timers.tick(14 * 86400_000 - 1);
  assert.equal(await restarted("192.0.2.1"),200);
  t.mock.timers.tick(1);
  assert.equal(await restarted("192.0.2.1"),401);
  assert.equal(await restarted("192.0.2.1", "Don’t skip testing"),303);
});
