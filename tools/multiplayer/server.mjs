import { createServer } from "node:http";
import { connect, isIP, createServer as createTCPServer } from "node:net";
import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { lstat, readFile, realpath, unlink } from "node:fs/promises";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { GUEST_REMOVED_MESSAGE, PEER_ERROR_CODES, VERSION } from "./web/protocol.mjs";

import { resolve, join } from "node:path";
const webDir = new URL("./web/", import.meta.url);
const files = new Map([
  ...["engine.mjs","game.mjs","world-protocol.mjs","setup-controls.mjs","archive-channel.mjs","radio-rain.mjs","relay-test.mjs"].map(name => ["/"+name,[name,"text/javascript; charset=utf-8"]]),
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/index.html", ["index.html", "text/html; charset=utf-8"]],
  ["/app.mjs", ["app.mjs", "text/javascript; charset=utf-8"]],
  ["/session.mjs", ["session.mjs", "text/javascript; charset=utf-8"]],
  ["/protocol.mjs", ["protocol.mjs", "text/javascript; charset=utf-8"]],
  ["/ship-preview.mjs", ["ship-preview.mjs", "text/javascript; charset=utf-8"]],
  ["/catalog.mjs", ["catalog.mjs", "text/javascript; charset=utf-8"]],
  ["/styles.css", ["styles.css", "text/css; charset=utf-8"]],
]);
const MAX_BODY = 64 * 1024;
const MAX_PENDING = 64;
const MAX_PENDING_BYTES = 256 * 1024;

const funnelAddress = Symbol("Funnel client address");

// Funnel terminates TLS. The first TURN request has a STUN header.
export function createLoungeIngress(httpPort, turnPort, turnSourceAddress, proxyHttpServer = null) {
  return createTCPServer(client => {
    const timer = setTimeout(() => client.destroy(), 5000);
    client.once("close", () => clearTimeout(timer));
    client.on("error", () => client.destroy());
    // Only the loopback Funnel listener supplies this PROXY v1 preamble.
    let preamble = "";
    function route() {
      if (proxyHttpServer && !client[funnelAddress]) {
        let byte;
        while ((byte = client.read(1)) !== null) {
          preamble += byte.toString("latin1");
          if (preamble.length > 107) return client.destroy();
          if (!preamble.endsWith("\r\n")) continue;
          const match = /^PROXY TCP([46]) ([^ ]+) ([^ ]+) (\d+) (\d+)\r\n$/.exec(preamble);
          if (!match || isIP(match[2]) !== Number(match[1]) || isIP(match[3]) !== Number(match[1])) return client.destroy();
          client[funnelAddress] = match[2];
          break;
        }
        if (!client[funnelAddress]) return;
      }
      const header = client.read(8);
      if (!header || header.length < 8) return;
      clearTimeout(timer);
      client.removeListener("readable", route);
      const isTurn = (header[0] & 0xc0) === 0 && header.readUInt32BE(4) === 0x2112a442;
      if (proxyHttpServer && !isTurn) {
        client.unshift(header);
        proxyHttpServer.emit("connection", client);
        client.resume();
        return;
      }
      // Firefox rejects a TURN allocation whose XOR-MAPPED-ADDRESS is loopback.
      const upstream = connect({host:"127.0.0.1", port:isTurn ? turnPort : httpPort,
        localAddress:isTurn ? turnSourceAddress : undefined});
      upstream.on("error", () => client.destroy());
      client.once("close", () => upstream.destroy());
      upstream.write(header);
      client.pipe(upstream).pipe(client);
    }
    client.on("readable", route);
  });
}

export function createTurnForwarder(turnPort, localAddress) {
  return createTCPServer(client => {
    const upstream = connect({host:"127.0.0.1", port:turnPort, localAddress});
    client.on("error", () => upstream.destroy());
    upstream.on("error", () => client.destroy());
    client.once("close", () => upstream.destroy());
    upstream.once("close", () => client.destroy());
    client.pipe(upstream).pipe(client);
  });
}

async function clearTurnSocket(path) {
  const entry = await lstat(path).catch(error => {
    if (error.code !== "ENOENT") throw error;
  });
  if (!entry) return;
  if (!entry.isSocket()) throw Error("The TURN socket path is occupied by a file");
  await unlink(path);
}

const diagnosticStates = {
  connection: ["new", "connecting", "connected", "disconnected", "failed", "closed"],
  ice: ["new", "checking", "connected", "completed", "disconnected", "failed", "closed"],
  gathering: ["new", "gathering", "complete"],
  dtls: ["new", "connecting", "connected", "closed", "failed"],
  sctp: ["connecting", "connected", "closed"],
  archives: ["connecting", "open", "closing", "closed"],
};

function peerDiagnostic(body) {
  if (typeof body.reference !== "string" || !/^[a-f0-9]{8}$/.test(body.reference) ||
      !["connected", "failed"].includes(body.outcome)) return null;
  const detail = {reference:body.reference, outcome:body.outcome};
  if (PEER_ERROR_CODES.includes(body.code)) detail.code = body.code;
  for (const [field, states] of Object.entries(diagnosticStates)) {
    if (states.includes(body[field])) detail[field] = body[field];
  }
  for (const field of ["relayOnly", "localCandidate", "relayCandidate", "remoteCandidate", "localDescription", "remoteDescription"]) {
    if (typeof body[field] === "boolean") detail[field] = body[field];
  }
  if (Number.isInteger(body.elapsedMs) && body.elapsedMs >= 0 && body.elapsedMs <= 86400000) detail.elapsedMs = body.elapsedMs;
  if (Number.isInteger(body.percent) && body.percent >= 0 && body.percent <= 100) detail.percent = body.percent;
  if (Array.isArray(body.iceCodes)) {
    detail.iceCodes = body.iceCodes.slice(0, 8).filter(code => Number.isInteger(code) && code >= 300 && code <= 799);
  }
  return detail;
}

function json(res, status, value) {
  const body = JSON.stringify(value);
  res.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(body), "cache-control": "no-store" });
  res.end(body);
}
async function readText(req) {
  let size = 0;
  const chunks = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size <= MAX_BODY) chunks.push(chunk);
  }
  if (size > MAX_BODY) throw Object.assign(new Error("payload too large"), { status: 413 });
  return Buffer.concat(chunks).toString("utf8");
}
async function readBody(req) {
  const text = await readText(req);
  try {
    const value = JSON.parse(text);
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error();
    return value;
  } catch {
    throw Object.assign(new Error("invalid json"), { status: 400 });
  }
}
function loungeAccess(passphrase, addressFile, requireFunnelAddress) {
  if (!passphrase?.trim()) throw Error("Empty Lounge passphrase");
  const digest = value => createHash("sha256").update(value.replace(/[‘’]/g, "'").replace(/\bDon't\b/g, "Dont")).digest();
  const expected = digest(passphrase);
  const {DatabaseSync} = createRequire(import.meta.url)("node:sqlite");
  const db = new DatabaseSync(addressFile ?? ":memory:");
  db.exec("PRAGMA secure_delete=ON; CREATE TABLE IF NOT EXISTS access (address TEXT PRIMARY KEY, expires INTEGER NOT NULL)");
  const forget = db.prepare("DELETE FROM access WHERE expires <= ?");
  const lookup = db.prepare("SELECT expires FROM access WHERE address = ?");
  const remember = db.prepare("INSERT OR REPLACE INTO access VALUES (?, ?)");
  const prune = () => forget.run(Date.now());
  prune();
  const timer = setInterval(prune, 60_000).unref();
  function close() {
    clearInterval(timer);
    db.close();
  }
  async function check(req, res, url) {
    const address = requireFunnelAddress ? req.socket[funnelAddress] : req.socket.remoteAddress;
    if (!address) {
      json(res, 403, {error:"Client address unavailable."});
      return false;
    }
    const addressKey = createHmac("sha256", expected).update(address).digest("hex");
    if (lookup.get(addressKey)?.expires > Date.now()) return true;

    const page = !url.pathname.startsWith("/api/") && (req.headers.accept || "").includes("text/html");
    if (!page) {
      json(res, 401, {error:"Enter the Lounge password to continue."});
      return false;
    }
    const submitted = req.method === "POST" && req.headers["content-type"]?.split(";")[0] === "application/x-www-form-urlencoded";
    if (submitted) {
      const password = new URLSearchParams(await readText(req)).get("password") || "";
      if (timingSafeEqual(digest(password), expected)) {
        remember.run(addressKey, Date.now() + 14 * 86400_000);
        res.writeHead(303, {"location":"?" + url.searchParams.toString(), "cache-control":"no-store"});
        res.end();
        return false;
      }
    }
    res.writeHead(401, {"content-type":"text/html; charset=utf-8","cache-control":"no-store",
      "content-security-policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"});
    res.end(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sargasso Lounge</title><style>:root{color-scheme:dark;font:1.1rem system-ui;background:#101820;color:#f0f5fa}main{max-width:22rem;margin:14vh auto;padding:1rem}label,input,button{display:block}input,button{font:inherit;padding:.65rem;margin:.5rem 0 1rem}input{width:100%;box-sizing:border-box}</style>
<main><h1>Sargasso Lounge</h1><form method="post"><label for="pass">Lounge password</label><input id="pass" name="password" type="password" autocomplete="current-password" required>
${submitted ? '<p role="alert">That password didn’t match. Try again.</p>' : ''}<button>Enter the Lounge</button></form></main></html>`);
    return false;
  }
  return {check, close};
}
function validSignal(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) return false;
  const keys = Object.keys(data);
  if (data.type === "offer" || data.type === "answer") {
    return keys.every(key => key === "type" || key === "sdp") && typeof data.sdp === "string";
  }
  if (data.type !== "ice" || !keys.every(key => key === "type" || key === "candidate")) return false;
  const c = data.candidate;
  if (c === null) return true;
  if (!c || typeof c !== "object" || Array.isArray(c)) return false;
  return Object.keys(c).every(key => ["candidate", "sdpMid", "sdpMLineIndex", "usernameFragment"].includes(key)) &&
    typeof c.candidate === "string" &&
    (c.sdpMid == null || typeof c.sdpMid === "string") &&
    (c.sdpMLineIndex == null || (Number.isInteger(c.sdpMLineIndex) && c.sdpMLineIndex >= 0)) &&
    (c.usernameFragment == null || typeof c.usernameFragment === "string");
}
export function createSignalingServer({ host = "127.0.0.1", port = 8670, iceServers = [], roomLimit = 32, maxPeers = 8, graceMs = 5000, pollGraceMs = 30000, allowedOrigins = [], siteDir = null, turn = null, passphrase = null, addressFile = null, requireFunnelAddress = false, onPeerDiagnostic = null } = {}) {
  if (!Number.isInteger(roomLimit) || roomLimit < 1 || !Number.isInteger(maxPeers) || maxPeers < 1 || maxPeers > 8 || !Number.isFinite(graceMs) || graceMs < 0 || !Number.isFinite(pollGraceMs) || pollGraceMs <= 0 || !Array.isArray(iceServers) || !Array.isArray(allowedOrigins)) throw new TypeError("invalid signaling configuration");

  const checkAccess = passphrase === null ? null : loungeAccess(passphrase, addressFile, requireFunnelAddress);
  const siteFiles = (async () => {
    const entries = new Map();
    if (!siteDir) return entries;
    const root = await realpath(resolve(siteDir));
    const manifest = JSON.parse(await readFile(join(root, 'site.json'), 'utf8'));
    if (manifest.format !== 'starwolf64-wasm-site-v1' || !manifest.files || typeof manifest.files !== 'object')
      throw Error('Invalid site manifest');
    if (manifest.publication?.policy !== 'byorom' || manifest.publication?.format !== 'starwolf64-publication-v1')
      throw Error('Site must pass the BYOROM publication audit');
    const prepared = JSON.parse(await readFile(join(root, 'prepared-assets.json'), 'utf8'));
    if (prepared.prepared !== false) throw Error('Prepared game assets cannot be hosted');
    if (manifest.publication.audit !== 'asset-audit.json')
      throw Error('Missing publication audit receipt');
    const auditBytes = await readFile(join(root, 'asset-audit.json'));
    if (createHash('sha256').update(auditBytes).digest('hex') !== manifest.publication.sha256)
      throw Error('Publication audit receipt failed verification');
    const audit = JSON.parse(auditBytes);
    const names = Object.keys(manifest.files).filter(name => name !== 'asset-audit.json');
    if (audit.format !== 'starwolf64-publication-v1' || audit.policy !== 'byorom' || audit.mod?.status !== 'pass' ||
        !audit.files || Object.keys(audit.files).length !== names.length ||
        names.some(name => audit.files[name]?.sha256 !== manifest.files[name]?.sha256 || audit.files[name]?.size !== manifest.files[name]?.size))
      throw Error('Publication audit does not cover the site files');
    const types = {html:'text/html; charset=utf-8',mjs:'text/javascript; charset=utf-8',js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',json:'application/json',wasm:'application/wasm',png:'image/png',jpg:'image/jpeg',txt:'text/plain; charset=utf-8',md:'text/plain; charset=utf-8'};
    for (const name of [...Object.keys(manifest.files), 'site.json', 'prepared-assets.json']) {
      if (!/^[A-Za-z0-9_./-]+$/.test(name) || name.split('/').some(part => !part || part === '.' || part === '..'))
        throw Error('Invalid site manifest path');
      if (/^(api|game|game-assets|portraits|prepared)(\/|$)/.test(name) || /(?:^|\/)ship-wireframes\.json$/.test(name) || /\.(?:o2r|otr|z64|v64|n64|glb|png|jpg|jpeg)$/i.test(name))
        throw Error('Site contains a ROM-derived or unreviewed asset path');
      const path = await realpath(join(root, name));
      if (!path.startsWith(root + '/')) throw Error('Site file escapes its directory');
      const bytes = await readFile(path);
      const metadata = manifest.files[name];
      if (metadata && (bytes.length !== metadata.size || createHash('sha256').update(bytes).digest('hex') !== metadata.sha256))
        throw Error('Published site file failed verification: ' + name);
      entries.set('/' + name, {bytes,type:types[name.split('.').at(-1)] || 'application/octet-stream'});
    }
    if (!entries.has('/index.html')) throw Error('Site has no index.html');
    entries.set('/', entries.get('/index.html'));
    if (entries.has('/multiplayer/index.html')) entries.set('/multiplayer/', entries.get('/multiplayer/index.html'));
    return entries;
  })();
  siteFiles.catch(() => {});
  const rooms = new Map();
  const timedOutRooms = new Set();
  let closing = false;
  const publicPeers = room => [...room.peers.values()].map(({ peer, slot, role, name, prepared, activity, percent, uplink }) => ({ peer, slot, role, name, prepared, activity, percent, uplink }));
  const event = (stream, type, data) => {
    if (!stream || stream.destroyed || stream.writableEnded) return;
    stream.write(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`);
    if (stream.writableLength > MAX_PENDING_BYTES) stream.destroy();
  };
  const rosterState = room => ({peers: publicPeers(room), failures: [...room.failures.values()]});
  const roster = room => {
    const snapshot = rosterState(room);
    for (const p of room.peers.values()) event(p.stream, "roster", snapshot);
  };
  function markPrepared(room, peer) {
    if (peer.prepared) return;
    peer.prepared = true;
    peer.activity = "ready";
    peer.percent = null;
    roster(room);
  }
  function remove(room, p, reason, failure = "Lounge connection timed out") {
    if (rooms.get(room.code) !== room || room.peers.get(p.peer) !== p) return;
    room.peers.delete(p.peer);
    clearTimeout(p.timer);
    clearInterval(p.heartbeat);
    if (closing || reason === "guest removed") event(p.stream, "room-closed", {reason});
    p.stream?.end();
    p.stream = null;
    if (!room.peers.size) {
      rooms.delete(room.code);
      if (reason === "host disconnected") {
        timedOutRooms.add(room.code);
        if (timedOutRooms.size > roomLimit) timedOutRooms.delete(timedOutRooms.values().next().value);
      }
      return;
    }
    if (closing) return;
    if (p.role === "host") {
      // Map insertion order preserves join order even when a newer guest reuses a slot.
      const next = room.peers.values().next().value;
      room.failures.delete(next.slot);
      next.role = "host";
      next.slot = 0;
      next.activity = next.prepared ? "ready" : "logging-in";
      next.percent = null;
    } else if (reason === "guest disconnected") {
      room.failures.set(p.slot, {peer:p.peer, name:p.name, role:p.role, slot:p.slot, failure});
    }
    for (const member of room.peers.values()) {
      member.pending = member.pending.filter(item => item.from !== p.peer);
      member.pendingBytes = member.pending.reduce((n, item) => n + item.bytes, 0);
    }
    roster(room);
  }
  function scheduleRemoval(room, p) {
    clearTimeout(p.timer);
    p.timer = setTimeout(() => remove(room, p, p.role === "host" ? "host disconnected" : "guest disconnected"), p.polling ? pollGraceMs : graceMs);
    p.timer.unref();
  }
  function addPeer(room, name, slot, prepared, polling) {
    let peer;
    do peer = randomBytes(16).toString("hex"); while (room.peers.has(peer));
    const p = { peer, prepared, activity: prepared ? "ready" : "logging-in", percent: null, polling, lastSignal: 0, token: randomBytes(32).toString("hex"), name, slot, role: slot === 0 ? "host" : "guest", stream: null, timer: null, heartbeat: null, pending: [], pendingBytes: 0 };
    room.failures.delete(slot);
    room.peers.set(peer, p);
    scheduleRemoval(room, p);
    return p;
  }
  function credentials(room, p) {
    return { room: room.code, polling: p.polling, hostLeaseMs: pollGraceMs, peer: p.peer, token: p.token, slot: p.slot, role: p.role, peers: publicPeers(room) };
  }
  function authorized(room, peer, token) {
    const p = typeof peer === "string" ? room.peers.get(peer) : null;
    return p && typeof token === "string" && p.token === token ? p : null;
  }
  function allowedOrigin(req) {
    if (!req.headers.origin) return true;
    try {
      const origin = new URL(req.headers.origin).origin;
      return origin === req.headers.origin && (origin === `${req.socket.encrypted ? "https" : "http"}://${req.headers.host}` || allowedOrigins.includes(origin));
    } catch { return false; }
  }
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url, "http://localhost");

      if (req.method === "POST" && !allowedOrigin(req)) return json(res, 403, { error: "origin denied" });
      if (checkAccess && !await checkAccess.check(req, res, url)) return;
      if(req.method==='GET' && url.pathname==='/multiplayer'){res.writeHead(302,{location:'/multiplayer/'});return res.end();}
      const publicPath=url.pathname;
      const multiplayerPath=url.pathname.startsWith('/multiplayer/');
      if(multiplayerPath) {
        const nested=url.pathname.slice('/multiplayer'.length);
        if(files.has(nested))url.pathname=nested;
      }
      if (/^\/(?:game|game-assets|portraits)(?:\/|$)/.test(url.pathname) || /(?:^|\/)ship-wireframes\.json$/.test(url.pathname))
        return json(res,404,{error:'not found'});
      if (req.method === 'GET' && url.pathname === '/api/game')
        return json(res,200,{available:false,reason:'Bring your own ROM to prepare the game in this browser.'});

      if (req.method === "GET" && url.pathname === "/api/config") {
        if (!turn) return json(res, 200, {protocol: VERSION, iceServers});
        const username = Math.floor(Date.now() / 1000 + 86400) + ":" + randomBytes(12).toString("hex");
        const credential = createHmac("sha1", turn.secret).update(username).digest("base64");
        return json(res, 200, {protocol: VERSION, iceTransportPolicy: "relay",
          iceServers: [...iceServers, {urls: turn.urls, username, credential}]});
      }
      if (req.method === 'GET' && siteDir && !publicPath.startsWith('/api/')) {
        const entry = (await siteFiles).get(publicPath);
        if (!entry) return json(res,404,{error:'not found'});
        res.writeHead(200, {'content-type':entry.type,'content-length':entry.bytes.length,'cache-control':checkAccess ? 'private, no-store' : 'no-cache','cross-origin-opener-policy':'same-origin','cross-origin-embedder-policy':'require-corp','cross-origin-resource-policy':'same-origin','x-content-type-options':'nosniff'});
        return res.end(entry.bytes);
      }
      if (req.method === "GET" && files.has(url.pathname)) {
        const [name, type] = files.get(url.pathname);
        try {
          const body = await readFile(new URL(name, webDir));
          res.writeHead(200, { "content-type": type, "content-length": body.length, "cache-control": checkAccess ? "private, no-store" : "no-cache", "cross-origin-opener-policy": "same-origin", "cross-origin-embedder-policy": "require-corp", "x-content-type-options": "nosniff" });
          return res.end(body);
        } catch (err) { if (err.code === "ENOENT") return json(res, 404, { error: "not found" }); throw err; }
      }
      if (req.method === "POST" && url.pathname === "/api/rooms") {
        const body = await readBody(req);
        if (typeof body.name !== "string" || !body.name.trim() || body.name.length > 32) return json(res, 400, { error: "invalid name" });
        if (rooms.size >= roomLimit) return json(res, 429, { error: "room limit reached" });
        let code;
        do code = randomBytes(5).toString("hex").toUpperCase(); while (rooms.has(code) || timedOutRooms.has(code));
        const room = { code, logId: randomBytes(6).toString("hex"), peers: new Map(), failures: new Map(), removedGuests: new Map() };
        rooms.set(code, room);
        return json(res, 200, credentials(room, addPeer(room, body.name, 0, body.prepared !== false, body.polling === true)));
      }
      const match = /^\/api\/rooms\/([A-Z0-9]+)\/(join|events|poll|signal|leave|kick|name|prepared|activity|peer-diagnostic)$/.exec(url.pathname);
      if (!match) return json(res, 404, { error: "not found" });
      const room = rooms.get(match[1]);
      if (!room) {
        if (["poll", "events"].includes(match[2]) && timedOutRooms.has(match[1]))
          return json(res, 410, {error: "Host connection timed out"});
        return json(res, 404, {error: "room not found"});
      }
      const action = match[2];
      if (req.method === "GET" && action === "events") {
        const p = authorized(room, url.searchParams.get("peer"), url.searchParams.get("token"));
        if (!p) return json(res, 403, { error: "auth failed" });
        if (p.polling) return json(res, 409, { error: "polling session" });
        clearTimeout(p.timer);
        clearInterval(p.heartbeat);
        const previous = p.stream;
        p.stream = res;
        previous?.end();
        res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache", connection: "keep-alive", "x-accel-buffering": "no" });
        res.flushHeaders();
        event(res, "roster", rosterState(room));
        for (const item of p.pending) event(res, "signal", { from: item.from, data: item.data });
        p.pending = [];
        p.pendingBytes = 0;
        p.heartbeat = setInterval(() => { res.write(": heartbeat\n\n"); if (res.writableLength > MAX_PENDING_BYTES) res.destroy(); }, 15000);
        p.heartbeat.unref();
        res.on("close", () => {
          if (p.stream !== res) return;
          p.stream = null;
          clearInterval(p.heartbeat);
          if (!closing) scheduleRemoval(room, p);
        });
        return;
      }
      if (req.method !== "POST" || action === "events") return json(res, 404, { error: "not found" });
      const body = await readBody(req);
      if (rooms.get(room.code) !== room) return json(res, 404, { error: "room not found" });
      if (action === "join") {
        if (typeof body.name !== "string" || !body.name.trim() || body.name.length > 32) return json(res, 400, { error: "invalid name" });
        const used = new Set([...room.peers.values()].map(p => p.slot));
        let slot = 1;
        while (slot < maxPeers && used.has(slot)) slot++;
        if (slot >= maxPeers) return json(res, 403, { error: "room full" });
        const p = addPeer(room, body.name, slot, body.prepared !== false, body.polling === true);
        roster(room);
        return json(res, 200, credentials(room, p));
      }
      const p = authorized(room, body.peer, body.token);
      if (!p) {
        const removed = room.removedGuests.get(body.peer);
        if (action === "poll" && removed && removed === body.token) return json(res, 410, {error:GUEST_REMOVED_MESSAGE});
        return json(res, 403, {error:"auth failed"});
      }
      if (action === "peer-diagnostic") {
        const target = room.peers.get(body.target);
        if (!target || target.role === p.role) return json(res, 400, {error:"Invalid diagnostic peer"});
        const detail = peerDiagnostic(body);
        if (!detail) return json(res, 400, {error:"Invalid peer diagnostic"});
        const now = Date.now();
        if (!p.diagnosticWindow || now - p.diagnosticWindow >= 60000) {
          p.diagnosticWindow = now;
          p.diagnosticCount = 0;
        }
        if (p.diagnosticCount >= 24) return json(res, 429, {error:"Diagnostic limit reached"});
        p.diagnosticCount++;
        onPeerDiagnostic?.({event:"lounge.webrtc", room:room.logId, side:p.role, slot:p.slot, targetSlot:target.slot, ...detail});
        return json(res, 200, {ok:true});
      }
      if (action === "kick") {
        if (p.role !== "host") return json(res, 403, {error:"Only the host can remove a guest"});
        const guest = room.peers.get(body.target);
        if (guest?.role !== "guest") return json(res, 404, {error:"Guest is no longer in the room"});
        room.removedGuests.set(guest.peer, guest.token);
        if (room.removedGuests.size > maxPeers) room.removedGuests.delete(room.removedGuests.keys().next().value);
        remove(room, guest, "guest removed");
        return json(res, 200, {ok:true});
      }
      if (action === "poll") {
        if (!p.polling || !Number.isSafeInteger(body.ack) || body.ack < 0 || body.ack > p.lastSignal)
          return json(res, 400, { error: "invalid signal acknowledgement" });
        scheduleRemoval(room, p);
        if (body.prepared === true) markPrepared(room, p);
        if (p.role === "host" && (body.uplink === null ||
            (Number.isSafeInteger(body.uplink) && body.uplink >= 0 && body.uplink <= 1000000000)) &&
            p.uplink !== body.uplink) {
          p.uplink = body.uplink;
          roster(room);
        }
        while (p.pending.length && p.pending[0].id <= body.ack)
          p.pendingBytes -= p.pending.shift().bytes;
        return json(res, 200, {
          ...rosterState(room),
          signals: p.pending.map(({id, from, data}) => ({id, from, data}))
        });
      }
      if (action === "leave") {
        const failure = typeof body.failure === "string" ? body.failure.trim().slice(0, 200) : "";
        remove(room, p, body.failed === true ? (p.role + " disconnected") : (p.role + " left"), failure || "Connection failed");
        return json(res, 200, { ok: true });
      }
      if (action === "activity") {
        const {activity, percent} = body;
        const working = p.role === "host" ? "hacking" : "synchronizing";
        const preparationFailed = p.role === "host" && activity === "preparation-failed";
        if ((activity !== working && activity !== "logging-in" && !preparationFailed) ||
            (percent !== null && (activity !== working || !Number.isInteger(percent) || percent < 0 || percent > 100)))
          return json(res, 400, {error: "Invalid preparation progress"});
        if (!p.prepared && (p.activity !== activity || p.percent !== percent)) {
          p.activity = activity;
          p.percent = percent;
          roster(room);
        }
        return json(res, 200, {ok: true});
      }
      if (action === "prepared") {
        markPrepared(room, p);
        return json(res, 200, { ok: true });
      }
      if (action === "name") {
        if (typeof body.name !== "string" || !body.name.trim() || body.name.length > 32) return json(res,400,{error:"invalid name"});
        p.name = body.name.trim();
        roster(room);
        return json(res,200,{ok:true});
      }
      const target = typeof body.to === "string" ? room.peers.get(body.to) : null;
      if (!target) return json(res, 404, { error: "target not found" });
      if (p.role === target.role) return json(res, 400, { error: "invalid routing" });
      if (!validSignal(body.data)) return json(res, 400, { error: "invalid signal" });
      const bytes = Buffer.byteLength(JSON.stringify({ from: p.peer, data: body.data }));
      if (target.stream) event(target.stream, "signal", { from: p.peer, data: body.data });
      else {
        if (target.pending.length >= MAX_PENDING || target.pendingBytes + bytes > MAX_PENDING_BYTES) return json(res, 429, { error: "signal queue full" });
        target.pending.push({ id: ++target.lastSignal, from: p.peer, data: body.data, bytes });
        target.pendingBytes += bytes;
      }
      return json(res, 200, { ok: true });
    } catch (err) {
      if (!res.headersSent) json(res, err.status || 500, { error: err.status ? err.message : "internal error" });
      else res.destroy();
    }
  });
  async function close() {
    closing = true;
    for (const room of rooms.values()) {
      for (const p of room.peers.values()) remove(room, p, "server closed");
    }
    await new Promise((resolve, reject) => {
      server.close(err => err && err.code !== "ERR_SERVER_NOT_RUNNING" ? reject(err) : resolve());
      server.closeAllConnections();
    });
  }
  if (checkAccess) server.once("close", checkAccess.close);
  return { server, close, prepare:async () => { await siteFiles; } };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    let host = "127.0.0.1", port = 8670, iceServers = [], siteDir = null;
    const allowedOrigins = [];
    for (let i = 2; i < process.argv.length; i++) {
      const arg = process.argv[i];
      if (arg === "--host" && process.argv[i + 1]) host = process.argv[++i];
      else if (arg === "--port" && process.argv[i + 1] !== undefined) port = Number(process.argv[++i]);
      else if (arg === "--site-dir" && process.argv[i + 1]) siteDir = process.argv[++i];
      else if (arg === "--ice-config" && process.argv[i + 1]) iceServers = JSON.parse(await readFile(process.argv[++i], "utf8"));
      else if (arg === "--origin" && process.argv[i + 1]) {
        const origin = process.argv[++i];
        if (new URL(origin).origin !== origin || !/^https?:\/\//.test(origin)) throw new Error("invalid origin");
        allowedOrigins.push(origin);
      }
      else throw new Error(`unknown or incomplete argument: ${arg}`);
    }
    if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error("invalid port");
    let turn = null;
    const secretFile = process.env.LOUNGE_TURN_SECRET_FILE;
    const turnUrl = process.env.LOUNGE_TURN_URL;
    const urls = [turnUrl, process.env.LOUNGE_TURN_FALLBACK_URL, process.env.LOUNGE_TURN_BACKUP_URL].filter(Boolean);
    if (secretFile || urls.length) {
      if (!secretFile || !turnUrl || urls.some(url => !/^turns?:[^\s]+$/.test(url))) throw Error("Invalid Lounge TURN configuration");
      const secret = (await readFile(secretFile, "utf8")).trim();
      if (!secret) throw Error("Empty Lounge TURN secret");
      turn = {secret, urls};
    }
    const ingressPort = Number(process.env.LOUNGE_INGRESS_PORT ?? 0);
    const localTurnPort = Number(process.env.LOUNGE_LOCAL_TURN_PORT ?? 3478);
    if (!Number.isInteger(ingressPort) || ingressPort < 0 || ingressPort > 65535 ||
        !Number.isInteger(localTurnPort) || localTurnPort < 1 || localTurnPort > 65535)
      throw Error("Invalid Lounge ingress ports");
    const onPeerDiagnostic = process.env.LOUNGE_WEBRTC_LOGS === "1"
      ? entry => console.log(JSON.stringify(entry)) : null;
    const passwordFile = process.env.LOUNGE_PASSWORD_FILE;
    const passphrase = passwordFile === undefined ? null : (await readFile(passwordFile, "utf8")).trimEnd();
    const requireFunnelAddress = Boolean(ingressPort && passphrase !== null);
    const addressFile = process.env.LOUNGE_ADDRESS_FILE;
    const { server, prepare } = createSignalingServer({ host, port, iceServers, allowedOrigins, siteDir, turn, passphrase, addressFile, requireFunnelAddress, onPeerDiagnostic });
    await prepare();
    const turnSocket = process.env.LOUNGE_TURN_SOCKET;
    const turnSourceAddress = process.env.LOUNGE_TURN_SOURCE_ADDRESS;
    if (turnSocket) {
      if (!turnSourceAddress) throw Error("The TURN socket requires a non-loopback source address");
      await clearTurnSocket(turnSocket);
      const forwarder = createTurnForwarder(localTurnPort, turnSourceAddress);
      await new Promise((resolve, reject) => {
        forwarder.once("error", reject);
        forwarder.listen(turnSocket, resolve);
      });
    }
    if (ingressPort) {
      server.once("listening", () =>
        createLoungeIngress(server.address().port, localTurnPort, turnSourceAddress, requireFunnelAddress ? server : null).listen(ingressPort, "127.0.0.1"));
    }
    server.listen(port, host, () => console.log(`READY http://${host.includes(":") ? `[${host}]` : host}:${server.address().port}/`));
  } catch (err) { console.error(err.message); process.exitCode = 1; }
}
