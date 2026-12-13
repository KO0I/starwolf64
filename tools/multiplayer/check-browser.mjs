import {spawn} from 'node:child_process';
import {mkdir, mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const i = process.argv.indexOf('--output');
if (i !== -1 && !process.argv[i + 1]) throw Error('--output requires a path');
const output = i < 0 ? fileURLToPath(new URL('../../build/multiplayer-check', import.meta.url)) : resolve(process.argv[i + 1]);
const urlIndex = process.argv.indexOf('--url');
if (urlIndex !== -1 && !process.argv[urlIndex + 1]) throw Error('--url requires a URL');
const hostedURL = urlIndex < 0 ? null : new URL(process.argv[urlIndex + 1]);
if (hostedURL && !['http:', 'https:'].includes(hostedURL.protocol)) throw Error('--url must use HTTP or HTTPS');
const romIndex=process.argv.indexOf('--rom');
if(romIndex<0 || !process.argv[romIndex+1])throw Error('Supply --rom with your local US 1.1 ROM.');
const romPath=resolve(process.argv[romIndex+1]);
const sleep = ms => new Promise(done => setTimeout(done, ms));
const report = {ok:false, assertions:{}, signalKinds:[], diagnostics:{}, errors:[]};
const requests = [], pending = new Map(), pages = [];
let server, chrome, ws, profile, id = 0, interrupted = false;
process.once('SIGINT', () => { interrupted = true; });
const deadline = Date.now() + 600000;
function assert(value, name, detail) {
  if (!value) throw Error(`${name}: ${JSON.stringify(detail)}`);
  report.assertions[name] = true;
}
function bound(promise, label, ms = 10000) {
  let timer;
  return Promise.race([promise, new Promise((_, reject) => {
    timer = setTimeout(() => reject(Error(`${label} timed out`)), Math.max(1, Math.min(ms, deadline - Date.now())));
  })]).finally(() => clearTimeout(timer));
}
function call(method, params = {}, sessionId) {
  if (interrupted) return Promise.reject(Error('Interrupted'));
  const requestId = ++id;
  return bound(new Promise((done, reject) => {
    pending.set(requestId, {done, reject});
    try { ws.send(JSON.stringify({id:requestId, method, params, ...(sessionId ? {sessionId} : {})})); }
    catch (error) { pending.delete(requestId); reject(error); }
  }), method).finally(() => pending.delete(requestId));
}
async function value(page, expression) {
  const result = await call('Runtime.evaluate', {expression, awaitPromise:true, returnByValue:true}, page.sessionId);
  if (result.exceptionDetails) throw Error(`Evaluation failed: ${JSON.stringify(result.exceptionDetails)}`);
  return result.result.value;
}
async function wait(label, fn, ms = 20000) {
  const end = Math.min(deadline, Date.now() + ms);
  let last;
  while (Date.now() < end && !interrupted) {
    last = await fn();
    if (last) return last;
    await sleep(100);
  }
  throw Error(`${label} timed out: ${JSON.stringify(last)}`);
}
async function page(label, url) {
  const {browserContextId} = await call('Target.createBrowserContext');
  const {targetId} = await call('Target.createTarget', {url:'about:blank', browserContextId});
  const {sessionId} = await call('Target.attachToTarget', {targetId, flatten:true});
  const p = {label, browserContextId, sessionId};
  pages.push(p);
  for (const method of ['Runtime.enable', 'Page.enable', 'Network.enable']) await call(method, method === 'Network.enable' ? {maxPostDataSize:131072} : {}, sessionId);
  await call('Emulation.setDeviceMetricsOverride', {width:1000,height:1100,deviceScaleFactor:1,mobile:false}, sessionId);
  if (label === 'guest2') {
    await call('Page.addScriptToEvaluateOnNewDocument', {source: `
      const fetchResponse = window.fetch;
      window.fetch = async (...args) => {
        const response = await fetchResponse(...args);
        if (new URL(response.url).pathname.endsWith('/poll') && response.status === 404) {
          window.STARWOLF_DELAYED_CLOSE_TEST = true;
          await new Promise(resolve => setTimeout(resolve, 300));
        }
        return response;
      };
      const original = EventSource.prototype.addEventListener;
      EventSource.prototype.addEventListener = function(type, listener, options) {
        if (type === 'room-closed') {
          window.STARWOLF_DELAYED_CLOSE_TEST = true;
          return original.call(this, type, event => setTimeout(() => listener.call(this, event), 300), options);
        }
        return original.call(this, type, listener, options);
      };
    `}, sessionId);
  }
  await call('Page.addScriptToEvaluateOnNewDocument', {source: `window.TEST_FILE_CHANGES=0;document.addEventListener('change',e=>{if(e.target.matches('input[type=file]'))window.TEST_FILE_CHANGES++;},true);`}, sessionId);
  await call('Page.navigate', {url}, sessionId);
  await wait(`${label} page`, async () => {
    try { return await value(p, 'Boolean(window.STARWOLF_MP && window.STARWOLF_MP_PROOF)'); }
    catch (error) { if (/context|navigat/i.test(String(error))) return false; throw error; }
  });
  return p;
}
async function prepareLocal(p) {
  await wait(p.label+' local ROM controls',()=>value(p,"Boolean(document.querySelector('[data-byorom-rom]'))"),30000);
  const handle=await call('Runtime.evaluate',{expression:"document.querySelector('[data-byorom-rom]')"},p.sessionId);
  if(!handle.result.objectId)throw Error('Local ROM input missing');
  await call('DOM.setFileInputFiles',{files:[romPath],objectId:handle.result.objectId},p.sessionId);
  await wait(p.label+' local preparation',async()=>{
    const state=await value(p,"({phase:window.STARWOLF_PREPARATION_SERVICE?.phase,error:window.STARWOLF_PREPARATION_SERVICE?.error})");
    if(state.phase==='error')throw Error(p.label+' preparation: '+state.error);
    return state.phase==='ready';
  },180000);
  assert(true,p.label+' prepares its own ROM locally');
}
async function receivedFromHost(guest, host) {
  await wait(guest.label+' receives verified archives',async()=>{
    const status=await value(guest,"({phase:window.STARWOLF_PREPARATION_SERVICE?.phase,error:window.STARWOLF_MP.error || window.STARWOLF_PREPARATION_SERVICE?.error})");
    if(status.error)throw Error(guest.label+' transfer: '+status.error);
    return status.phase==='ready';
  },180000);
  const descriptor = p => value(p, `(()=>{const s=window.STARWOLF_PREPARATION_SERVICE;return {fingerprint:s.fingerprint,archives:s.archives.map(a=>({name:a.name,size:a.bytes.length,sha256:a.sha256})).sort((a,b)=>a.name.localeCompare(b.name))};})()`);
  const [expected,actual]=await Promise.all([descriptor(host),descriptor(guest)]);
  assert(expected.archives.length===3 && /^[a-f0-9]{64}$/.test(expected.fingerprint) &&
    expected.archives.every(a=>a.size>0 && /^[a-f0-9]{64}$/.test(a.sha256)) && JSON.stringify(actual)===JSON.stringify(expected),
    guest.label+' receives matching verified fingerprint and archives',{expected,actual});
  assert(await value(guest, "document.getElementById('preparation-panel').hidden && window.TEST_FILE_CHANGES===0"),
    guest.label+' has no preparation UI or file selection');
}
const state = p => value(p, 'window.STARWOLF_MP.state');
const events = p => value(p, 'window.STARWOLF_MP_PROOF');
const invoke = (p, method, ...args) => value(p, `window.STARWOLF_MP.${method}(...${JSON.stringify(args)})`);
const choosePilot = (page,selection) => value(page, `(() => {
  const choice = ${JSON.stringify(selection)};
  document.getElementById('pilot-' + choice.pilot).click();
  const vehicle = document.getElementById('vehicle');
  vehicle.value = choice.vehicle;
  vehicle.dispatchEvent(new Event('change',{bubbles:true}));
  document.getElementById('hue-' + choice.hue).click();
  document.getElementById('save-pilot').click();
})()`);
const chooseVersus = (page,stage,rules) => value(page, `(() => {
  const mode = document.getElementById('mode');
  mode.value = 'versus'; mode.dispatchEvent(new Event('change',{bubbles:true}));
  const map = document.getElementById('map');
  map.value = ${JSON.stringify(stage)}; map.dispatchEvent(new Event('change',{bubbles:true}));
  const rules = document.getElementById('rules');
  rules.value = ${JSON.stringify(rules)}; rules.dispatchEvent(new Event('change',{bubbles:true}));
  document.getElementById('save-match').click();
})()`);
async function joinViaUI(guest,code,name) {
  await value(guest, 'document.getElementById("name").value = ' + JSON.stringify(name) +
    '; document.getElementById("code").value = ' + JSON.stringify(code) +
    '; document.getElementById("join").click()');
}

async function screenshot(name) {
  if (!pages.length || ws?.readyState !== WebSocket.OPEN) return;
  const shot = await call('Page.captureScreenshot', {format:'png'}, pages[0].sessionId);
  await writeFile(resolve(output, name), Buffer.from(shot.data, 'base64'));
}
await mkdir(output, {recursive:true});
try {
  if (!hostedURL) {
    const {createSignalingServer} = await import('./server.mjs');
    server = createSignalingServer({host:'127.0.0.1', port:0});
    await bound(new Promise((done, reject) => { server.server.once('error', reject); server.server.listen(0, '127.0.0.1', done); }), 'server startup');
  }
  if(!hostedURL)throw Error('Provide --url for an audited BYOROM site.');
  const url = hostedURL?.href ?? `http://127.0.0.1:${server.server.address().port}/`;
  report.url = url;
  profile = await mkdtemp(resolve(tmpdir(), 'starship-mp-'));
  chrome = spawn('/usr/bin/chromium', ['--headless', '--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], {stdio:['ignore','ignore','pipe']});
  const debuggerUrl = await bound(new Promise((done, reject) => {
    let stderr = '';
    chrome.once('error', reject);
    chrome.once('exit', (code, signal) => reject(Error(`Chromium exited: ${code ?? signal}; ${stderr}`)));
    chrome.stderr.on('data', chunk => { stderr = (stderr + chunk).slice(-12000); const match = stderr.match(/DevTools listening on (ws:\/\/\S+)/); if (match) done(match[1]); });
  }), 'Chromium startup', 15000);
  ws = new WebSocket(debuggerUrl);
  await bound(new Promise((done, reject) => { ws.onopen = done; ws.onerror = reject; }), 'CDP connect');
  ws.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const entry = pending.get(message.id);
      if (entry) { pending.delete(message.id); message.error ? entry.reject(Error(JSON.stringify(message.error))) : entry.done(message.result); }
    } else if (message.method === 'Network.requestWillBeSent') {
      const request = message.params.request;
      if (new URL(request.url).pathname.endsWith('/signal')) requests.push({method:request.method, postData:request.postData});
    } else if (message.method === 'Runtime.exceptionThrown') report.errors.push(message.params.exceptionDetails);
  };
  ws.onclose = () => { for (const entry of pending.values()) entry.reject(Error('CDP disconnected')); pending.clear(); };
  const host = await page('host', url), guest1 = await page('guest1', url), guest2 = await page('guest2', url);
  report.environment = await value(host, '({secureContext:window.isSecureContext,randomUUID:typeof crypto.randomUUID})');
  await value(host, 'document.getElementById("name").value = "Host"; document.getElementById("host").click()');
  const hostState = await wait('host creates room', async () => {
    const current = await state(host);
    if (current.phase === 'error') throw Error(current.error);
    return current.room ? current : false;
  });
  assert(hostState.room, 'host created room', hostState);
  assert(await value(host, "!document.getElementById('preparation-panel').hidden"), 'host sees preparation controls');
  await value(host, "window.scrollTo(0,document.documentElement.scrollHeight);window.TEST_SCROLL_START=scrollY;window.TEST_SCROLL_MIN=scrollY;addEventListener('scroll',()=>window.TEST_SCROLL_MIN=Math.min(window.TEST_SCROLL_MIN,scrollY))");
  await joinViaUI(guest1,hostState.room,'Guest 1');
  await wait('early guest joins before host preparation',async()=>{
    const [h,g]=await Promise.all([state(host),state(guest1)]);
    return h.setup?.members.length===2 && g.room===hostState.room;
  });
  assert(await value(guest1, "document.getElementById('preparation-panel').hidden && window.STARWOLF_PREPARATION_SERVICE.phase!=='ready' && window.TEST_FILE_CHANGES===0"),
    'early guest waits without preparation controls');
  await value(guest1, `(() => {
    window.testActivity = new Set();
    const observe = () => {
      for (const card of document.querySelectorAll('#peers .squadron-card')) {
        window.testActivity.add(card.dataset.activity + ' ' + card.querySelector('.roster-detail').textContent);
        const bar = card.querySelector('progress');
        if (card.dataset.activity === 'hacking' && bar && !bar.hidden && bar.value > 0 && bar.value < 100)
          window.testActivity.add('remote progress bar');
      }
    };
    observe();
    new MutationObserver(observe).observe(document.getElementById('peers'), {subtree:true,childList:true,attributes:true});
  })()`);
  await prepareLocal(host);
  await receivedFromHost(guest1,host);
  await wait('early guest receives setup',async()=> (await state(guest1)).phase==='connected',30000);
  const activity = await value(guest1,'[...window.testActivity]');
  assert(activity.includes('remote progress bar') && activity.includes('logging-in Logging in') && activity.some(text => /^hacking Hacking [1-9]\d?%$/.test(text)) &&
    activity.some(text => /^synchronizing Synchronizing /.test(text)) && activity.includes('ready Choosing a pilot'),
    'waiting guest sees login, host extraction percentage, synchronization and unknown pilot', activity);
  await sleep(500);
  const scroll=await value(host,'({start:window.TEST_SCROLL_START,min:window.TEST_SCROLL_MIN,end:scrollY})');
  assert(scroll.min>=scroll.start-2,'room and roster activity does not scroll host upward',scroll);
  await choosePilot(host,{pilot:'wolf',vehicle:'wolfen',hue:0});
  await wait('host confirms pilot alone',async () => (await state(host)).setup?.members[0].selection?.pilot === 'wolf');
  report.assertions['host configures a pilot before guest selections'] = true;
  await value(host,"document.getElementById('ship-preview').scrollIntoView({block:'center'})");
  await wait('ship geometry ready',async () => value(host,'window.STARWOLF_SHIP_PREVIEW.state.ready'));
  const startFrame = await value(host,'window.STARWOLF_SHIP_PREVIEW.state.frames');
  await wait('ship floats and rotates',async () => (await value(host,'window.STARWOLF_SHIP_PREVIEW.state.frames')) > startFrame+3);
  report.assertions['ship preview animates when visible'] = true;
  for (const ship of ['arwing','wolfen','katt_fighter','vitzy_fighter']) {
    await value(host,"document.getElementById('vehicle').value="+JSON.stringify(ship)+";document.getElementById('vehicle').dispatchEvent(new Event('change',{bubbles:true}))");
    const preview = await value(host,'window.STARWOLF_SHIP_PREVIEW.state');
    assert(preview.ship===ship && preview.ready && preview.edges>50,'wireframe matches '+ship,preview);
  }
  await screenshot('ship-preview.png');
  await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]},host.sessionId);
  await wait('reduced motion stops ship',async () => !(await value(host,'window.STARWOLF_SHIP_PREVIEW.state.animated')));
  const still = await value(host,"document.getElementById('ship-preview').toDataURL()");
  await sleep(300);
  assert(await value(host,"document.getElementById('ship-preview').toDataURL()")===still,'reduced-motion preview stays stationary',null);
  await call('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'no-preference'}]},host.sessionId);
  await value(host,"document.getElementById('vehicle').value='wolfen';document.getElementById('vehicle').dispatchEvent(new Event('change',{bubbles:true}))");
  await chooseVersus(host,'sector_z','time');
  await wait('host configures existing versus map',async () => (await state(host)).setup.match.stage === 'sector_z');
  assert((await state(host)).setup.members[0].selection===null,'preview edits withdraw the old confirmed loadout');
  await choosePilot(host,{pilot:'wolf',vehicle:'wolfen',hue:0});
  await wait('first guest receives setup',async () => {
    const s = await state(guest1);
    return s.phase === 'connected' && s.setup?.match.stage === 'sector_z';
  });
  await choosePilot(guest1,{pilot:'wolf',vehicle:'arwing',hue:0});
  await wait('host resolves duplicate hue',async () => {
    const s = await state(guest1), selected = s.setup?.members.find(member => member.peer === s.peer)?.selection;
    return selected?.pilot === 'wolf' && selected.hue !== 0;
  });
  const firstSetup = (await state(host)).setup;
  const wolfChoices = firstSetup.members.map(member => member.selection).filter(Boolean);
  assert(wolfChoices.length === 2 && new Set(wolfChoices.map(choice => choice.hue)).size === 2 &&
    wolfChoices.some(choice => choice.vehicle === 'arwing') && wolfChoices.some(choice => choice.vehicle === 'wolfen'),
    'host confirms mixed aircraft and distinct duplicate-pilot hues',wolfChoices);
  for (const p of [host,guest1]) await value(p, "window.scrollTo(0,document.documentElement.scrollHeight);window.TEST_SCROLL_START=scrollY;window.TEST_SCROLL_MIN=scrollY;addEventListener('scroll',()=>window.TEST_SCROLL_MIN=Math.min(window.TEST_SCROLL_MIN,scrollY))");
  await joinViaUI(guest2,hostState.room,'Guest 2');
  await receivedFromHost(guest2,host);
  await wait('late guest receives current setup',async () => {
    const s = await state(guest2);
    return s.phase === 'connected' && s.setup?.match.stage === 'sector_z' &&
      s.setup.match.rules === 'time' && s.setup.members.filter(member => member.selection?.pilot === 'wolf').length === 2;
  });
  report.assertions['late guest receives current selections and map'] = true;
  await sleep(500);
  for (const p of [host,guest1]) {
    const lateScroll=await value(p,'({start:window.TEST_SCROLL_START,min:window.TEST_SCROLL_MIN,end:scrollY})');
    assert(lateScroll.min>=lateScroll.start-2,'late roster activity does not scroll '+p.label+' upward',lateScroll);
  }
  for(const p of [host,guest1,guest2]) {
    await wait(p.label+' confirmed roster wireframes',()=>value(p,`(()=>{
      const setup=window.STARWOLF_MP.state.setup;
      return setup.members.filter(m=>m.selection).every(member=>{
        const card=[...document.querySelectorAll('#peers .squadron-card')].find(card=>card.dataset.peer===member.peer);
        const canvas=card?.querySelector('canvas[aria-label$="wireframe preview"]'),image=card?.querySelector('img'),ctx=canvas?.getContext('2d');
        if(!ctx || !image.complete || !image.naturalWidth || canvas.hidden)return false;
        const colors=['#e7e0ff','#ffcf51','#79e98e','#7cf4ff','#8da7ff','#ce98ff','#ff94c5','#ffa16a'];
        if(ctx.strokeStyle!==colors[member.selection.hue])return false;
        return ctx.getImageData(0,0,canvas.width,canvas.height).data.some((v,i)=>i%4===3&&v>0);
      });
    })()`));
  }
  assert(true,'all peers see confirmed portraits and hue-colored roster wireframes');

  await wait('radio images loaded',async () => value(host, `[...document.querySelectorAll('#pilot-cards img')].every(img => img.complete && img.naturalWidth === 44 && img.naturalHeight === 44)`));
  assert(await value(host, `document.querySelectorAll('#pilot-cards img').length === 11 && document.getElementById('pilot-vitzy').disabled && document.getElementById('pilot-vitzy').parentElement.textContent.includes('portrait pending')`),
    'real radio portraits and unavailable Vitzy card displayed',null);
  assert(await value(guest1, `document.getElementById('match-form').hidden`),'only host sees match configuration controls',null);
  await value(host, `(() => {
    const mode = document.getElementById('mode');
    mode.value = 'campaign'; mode.dispatchEvent(new Event('change',{bubbles:true}));
    const crew = document.getElementById('crew');
    crew.value = 'star_fox'; crew.dispatchEvent(new Event('change',{bubbles:true}));
    document.getElementById('save-match').click();
  })()`);
  await wait('campaign crew setting synchronizes',async () => (await Promise.all([host,guest1,guest2].map(state))).every(s =>
    s.setup?.match.kind === 'campaign' && s.setup.match.crew === 'star_fox' && s.setup.members.every(member => member.selection === null)));
  assert(await value(guest1, `document.getElementById('pilot-wolf').disabled && !document.getElementById('pilot-fox_original').disabled && [...document.getElementById('vehicle').options].find(option => option.value === 'wolfen').disabled`),
    'main-game setup enforces crew and matching aircraft',null);
  await value(host, "document.getElementById('pilot-katt').click(); document.getElementById('save-pilot').click()");
  await wait('Katt signature ship confirmed',async () => {
    const s = await state(host);
    return s.setup.members.find(member => member.peer === s.peer)?.selection?.vehicle === 'katt_fighter';
  });
  assert(await value(host, "document.getElementById('vehicle').value === 'katt_fighter'"),
    'Katt receives her unique starting fighter',null);
  for (const page of [host,guest1,guest2]) {
    await choosePilot(page,{pilot:'fox_original',vehicle:'arwing',hue:0});
    await wait(page.label + ' confirms original Fox',async () => {
      const s = await state(page);
      return s.setup?.members.find(member => member.peer === s.peer)?.selection?.pilot === 'fox_original';
    });
  }
  const foxSetup = (await state(host)).setup;
  assert(new Set(foxSetup.members.map(member => member.selection.hue)).size === 3,
    'three original Fox pilots keep distinct accepted hues',foxSetup);
  await wait('RTC connections', async () => {
    const [h, a, b] = await Promise.all([host, guest1, guest2].map(state));
    return h.connections.filter(c => c.state === 'connected').length === 2 && [a,b].every(s => s.connections.some(c => c.state === 'connected'));
  }, 30000);
  report.assertions['three browsers connected over RTC'] = true;
  const [a, b] = await Promise.all([guest1, guest2].map(state));
  assert(a.slot > 0 && b.slot > 0 && a.slot !== b.slot, 'guest slots are distinct', {a,b});
  const input = {seq:1, stickX:0.5, stickY:-0.25, buttons:1, spawn:0};
  const snapshot = {tick:1, players:[{slot:0,x:1,y:2,z:3,spawn:0},{slot:a.slot,x:4,y:5,z:6,spawn:0},{slot:b.slot,x:7,y:8,z:9,spawn:0}], acks:[{slot:a.slot,seq:1}]};
  await invoke(guest1, 'sendInput', input);
  await wait('host receives input', async () => (await events(host)).inputs.length === 1);
  const first = (await events(host)).inputs[0];
  assert(first.peer === a.peer && first.slot === a.slot && first.message.seq === 1, 'input is bound to guest slot', first);
  await invoke(host, 'publishSnapshot', snapshot);
  await wait('guests receive snapshot', async () => (await Promise.all([guest1, guest2].map(events))).every(e => e.snapshots.length === 1));
  for (const p of [guest1, guest2]) {
    const received = (await events(p)).snapshots[0];
    assert(received.tick === snapshot.tick && JSON.stringify(received.players) === JSON.stringify(snapshot.players) && JSON.stringify(received.acks) === JSON.stringify(snapshot.acks), `${p.label} received full snapshot`, received);
  }
  await invoke(guest1, 'sendInput', input);
  await invoke(host, 'publishSnapshot', snapshot);
  await sleep(700);
  const observed = await Promise.all([host, guest1, guest2].map(events));
  assert(observed[0].inputs.length === 1 && observed[1].snapshots.length === 1 && observed[2].snapshots.length === 1, 'stale messages ignored', observed);
  assert(observed[0].snapshots.length === 0 && observed[1].inputs.length === 0 && observed[2].inputs.length === 0, 'messages delivered to intended roles', observed);
  report.diagnostics = Object.fromEntries(await Promise.all([host, guest1, guest2].map(async p => [p.label, await invoke(p, 'getDiagnostics')])));
  const channels = Object.values(report.diagnostics).flatMap(d => d.connections.flatMap(c => c.channels));
  assert(channels.some(c => c.messagesSent > 0) && channels.some(c => c.messagesReceived > 0), 'RTC data channels transmitted and received messages', channels);
  assert(Object.values(report.diagnostics).every(d => d.connections.some(c => c.selectedCandidatePair)), 'RTC candidate paths selected', report.diagnostics);
  await screenshot('connected.png');
  await value(host, "document.getElementById('pilot-panel').scrollIntoView({block:'start'})");
  await screenshot('pilot-selection.png');

  await call('Emulation.setDeviceMetricsOverride', {width:390,height:844,deviceScaleFactor:1,mobile:true}, host.sessionId);
  assert(await value(host, 'document.documentElement.scrollWidth <= window.innerWidth'), 'mobile page fits viewport', null);
  await screenshot('mobile.png');
  await call('Emulation.setDeviceMetricsOverride', {width:1000,height:1100,deviceScaleFactor:1,mobile:false}, host.sessionId);
  const stableHue = (await state(guest2)).setup.members.find(member => member.peer === b.peer).selection.hue;
  await invoke(guest1, 'close');
  await wait('guest departure', async () => {
    const [h, g] = await Promise.all([state(host), state(guest2)]);
    return h.connections.filter(c => c.state === 'connected').length === 1 && g.connections.some(c => c.state === 'connected');
  });
  assert((await state(guest2)).setup.members.find(member => member.peer === b.peer).selection.hue === stableHue,'departure preserves remaining pilot hue',null);
  await invoke(guest2, 'sendInput', {...input,seq:2});
  await wait('remaining guest input', async () => (await events(host)).inputs.some(e => e.slot === b.slot && e.message.seq === 2));
  await invoke(host, 'publishSnapshot', {...snapshot,tick:2,acks:[{slot:b.slot,seq:2}]});
  await wait('remaining guest snapshot', async () => (await events(guest2)).snapshots.some(s => s.tick === 2));
  report.assertions['remaining guest exchanges after departure'] = true;
  const replacement = await page('replacement',url);
  await joinViaUI(replacement,hostState.room,'Replacement');
  await receivedFromHost(replacement,host);
  await wait('replacement receives room setup',async () => {
    const s = await state(replacement);
    return s.phase === 'connected' && s.setup?.members.some(member => member.peer === s.peer);
  });
  const replacementState = await state(replacement);
  assert(replacementState.slot === a.slot && replacementState.peer !== a.peer,'reused slot has a new peer identity',replacementState);
  await choosePilot(replacement,{pilot:'fox_original',vehicle:'arwing',hue:0});
  await wait('replacement pilot confirmed',async () => {
    const s = await state(replacement);
    return Boolean(s.setup.members.find(member => member.peer === s.peer)?.selection);
  });
  await value(host,"document.getElementById('send-state').click()");
  await wait('replacement receives UI snapshot',async () => (await events(replacement)).snapshots.length > 0);
  const replacementSnapshot = (await events(replacement)).snapshots[0];
  assert(replacementSnapshot.acks.find(ack => ack.slot === replacementState.slot)?.seq === 0,
    'reused slot does not inherit old peer input acknowledgments',replacementSnapshot);
  assert((await state(guest2)).setup.members.find(member => member.peer === b.peer).selection.hue === stableHue,
    'replacement does not recolor remaining duplicate pilots',null);
  await screenshot('screenshot.png');
  await invoke(host, 'close');
  await wait('next guest hosts the same room', async () => {
    const s = await state(guest2);
    return s.room === hostState.room && s.role === 'host' && s.slot === 0 && s.phase === 'connected';
  },45000);
  await wait('replacement connects to the promoted host', async () => {
    const s = await state(replacement);
    return s.phase === 'connected' && s.setup?.members.some(m => m.peer === b.peer && m.slot === 0);
  });
  assert(await value(guest2, "!document.getElementById('match-form').hidden"), 'promoted host can edit room settings');
  await invoke(guest2, 'close');
  await wait('last player becomes host', async () => (await state(replacement)).role === 'host');
  await invoke(replacement, 'close');
  report.finalStates = Object.fromEntries(await Promise.all([host, guest1, guest2, replacement].map(async p => [p.label, await state(p)])));
  const recorded = await Promise.all([host, guest1, guest2, replacement].map(events));
  assert(recorded.every(events => events.errors.length === 0), 'no session errors during normal departure', recorded.map(events => events.errors));
  await sleep(250);
  const bodies = requests.map(request => {
    assert(request.method === 'POST' && typeof request.postData === 'string', 'signal request captured', request);
    return JSON.parse(request.postData);
  });
  report.signalKinds = [...new Set(bodies.map(body => body.data?.type))].sort();
  assert(bodies.length && bodies.every(body => ['offer','answer','ice'].includes(body.data?.type)), 'signaling contains only offer answer and ice', report.signalKinds);
  assert(report.signalKinds.includes('offer') && report.signalKinds.includes('answer'), 'offer and answer captured', report.signalKinds);
  assert(report.errors.length === 0, 'no uncaught browser exceptions', report.errors);
  const waitingHost = await page('waitingHost', url);
  await value(waitingHost, "document.getElementById('host').click()");
  const waitingRoom = await wait('waiting host room', async () => (await state(waitingHost)).room);
  await joinViaUI(guest1, waitingRoom, 'Returning guest');
  await wait('prepared guest joins waiting host', async () => (await state(guest1)).room === waitingRoom);
  assert(await value(guest1, "window.STARWOLF_MP.setup === null && document.getElementById('pilot-panel').checkVisibility() && document.getElementById('save-pilot').disabled"),
    'prepared guest can choose a pilot before receiving the room settings');
  await value(guest1, "document.getElementById('pilot-leon').click(); document.getElementById('hue-3').click(); window.STARWOLF_MP.fail('Test connection failure')");
  await wait('guest connection ends', async () => (await state(guest1)).phase === 'error');
  assert(await value(guest1, "document.getElementById('pilot-leon').checkVisibility() || document.getElementById('pilot-leon').parentElement.checkVisibility()"),
    'pilot picker stays visible after connection failure');
  await value(guest1, "document.getElementById('join').click()");
  await wait('prepared guest rejoins same room', async () => (await state(guest1)).phase === 'joining' && (await state(guest1)).room === waitingRoom);
  assert(await value(guest1, "document.getElementById('pilot-leon').checked && document.getElementById('hue-3').checked"),
    'room retry keeps the chosen pilot and hue');
  await invoke(guest1, 'close');
  await invoke(waitingHost, 'close');
  report.ok = true;
} catch (error) {
  report.failure = String(error?.stack || error);
  report.finalStates = {};
  for (const page of pages) {
    try { report.finalStates[page.label] = {state:await state(page), events:await events(page)}; }
    catch { /* A crashed target may not be inspectable. */ }
  }
  process.exitCode = interrupted ? 130 : 1;
  try { await screenshot('failure.png'); } catch (error) { report.screenshotError = String(error); }
} finally {
  if (ws?.readyState === WebSocket.OPEN && !interrupted) for (const p of pages) try { await call('Target.disposeBrowserContext', {browserContextId:p.browserContextId}); } catch {}
  ws?.close();
  for (const entry of pending.values()) entry.reject(Error('Checker finished'));
  pending.clear();
  if (chrome && chrome.exitCode === null && chrome.signalCode === null) {
    chrome.kill('SIGTERM');
    await Promise.race([new Promise(done => chrome.once('exit', done)), sleep(2000)]);
    if (chrome.exitCode === null && chrome.signalCode === null) chrome.kill('SIGKILL');
  }
  if (server) { server.server.closeAllConnections(); try { await Promise.race([server.close(), sleep(3000)]); } catch (error) { report.errors.push({cleanup:String(error)}); } }
  if (profile) await rm(profile, {recursive:true,force:true}).catch(() => {});
  await writeFile(resolve(output, 'result.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify({ok:report.ok,assertions:report.assertions,failure:report.failure,output}, null, 2));
}
