import test from 'node:test';
import assert from 'node:assert/strict';
import {BrowserSession} from './web/session.mjs';
import {encodeMessage,decodeMessage,VERSION} from './web/protocol.mjs';
import {DEFAULT_MATCH} from './web/catalog.mjs';
test('host attributes anonymous status, relays confirmation and withdrawal, and preserves locked loadouts',t=>{
  const host='0'.repeat(31)+'1',guest='0'.repeat(31)+'2',observer='0'.repeat(31)+'3';
  const session=new BrowserSession({baseURL:'https://example.test',iceServers:[]});
  Object.assign(session,{role:'host',phase:'connected',peer:host,slot:0,
    setup:{revision:0,match:{...DEFAULT_MATCH},members:[host,guest,observer].map((peer,slot)=>({peer,slot,selection:null,status:'hacking',hue:0}))}});
  const frames=[],sender={peer:guest,slot:1,hello:true,closed:false};
  const channel={label:'control',readyState:'open',bufferedAmount:0,send(frame){frames.push({to:guest,msg:decodeMessage(frame)});}};
  session.attachChannel(sender,channel);
  const watching={peer:observer,slot:2,hello:true,closed:false,control:{readyState:'open',bufferedAmount:0,send(frame){frames.push({to:observer,msg:decodeMessage(frame)});}}};
  session.links.set(guest,sender);session.links.set(observer,watching);
  t.after(()=>{for(const link of session.links.values())clearTimeout(link.timer);});
  channel.onmessage({data:encodeMessage({type:'pilot-status',version:VERSION,status:'signing-in',hue:3})});
  assert.equal(session.setup.members[1].status,'signing-in');assert.equal(session.setup.members[1].hue,3);
  assert.equal(session.setup.members[2].status,'hacking');
  assert.ok(frames.some(({to,msg})=>to===observer&&msg.type==='room-state'&&msg.setup.members[1].hue===3));
  session.acceptSelection(guest,{pilot:'fox_original',vehicle:'arwing',hue:3});
  let withdrawals=0;session.addEventListener('selection-withdrawn',()=>withdrawals++);
  channel.onmessage({data:encodeMessage({type:'pilot-status',version:VERSION,status:'signing-in',hue:4})});
  assert.equal(session.setup.members[1].selection,null);assert.equal(withdrawals,1);
  session.acceptSelection(guest,{pilot:'fox_original',vehicle:'arwing',hue:4});
  session.acceptSelection(guest,{pilot:'wolf',vehicle:'wolfen',hue:4});
  assert.equal(withdrawals,2,'direct replacement also invalidates old admission');
  const locked=structuredClone(session.setup);session.lockedLoadouts.add(guest);
  channel.onmessage({data:encodeMessage({type:'pilot-status',version:VERSION,status:'hacking',hue:0})});
  assert.deepEqual(session.setup,locked);
  assert.throws(()=>session.acceptSelection(guest,{pilot:'fox_original',vehicle:'arwing',hue:0}),/locked/i);
});

function closingPeer(t) {
  t.mock.timers.enable({apis:['setTimeout']});
  const session=new BrowserSession({baseURL:'https://example.test',iceServers:[],timeoutMs:100});
  const host='1'.repeat(32),peer='2'.repeat(32),errors=[];
  Object.assign(session,{role:'host',phase:'connected',peer:host,slot:0,
    peers:[{peer:host,slot:0,role:'host'},{peer,slot:1,role:'guest'}]});
  const link={peer,slot:1,hello:true,closed:false,abort:new AbortController(),pc:{close(){}},timer:null};
  const channel={label:'control',readyState:'open',close(){this.readyState='closed';this.onclose?.();}};
  session.attachChannel(link,channel);session.links.set(peer,link);
  session.addEventListener('error',event=>errors.push(event.detail.message));
  t.after(()=>session.finish('closed'));
  return {session,channel,errors,host,peer};
}

test('a normal peer departure cancels a transport error that arrives before the room notice',t=>{
  const {session,channel,errors,host}=closingPeer(t);
  channel.onerror();
  assert.equal(session.links.size,0,'failed transport is removed immediately');
  assert.deepEqual(errors,[]);
  session.updateRoster([{peer:host,slot:0,role:'host'}]);
  t.mock.timers.tick(101);
  assert.deepEqual(errors,[]);
  assert.equal(session.departureTimers.size,0);
});

test('an unexplained lost transport still reports an error after its bounded membership wait',t=>{
  const {session,channel,errors}=closingPeer(t);
  channel.onerror();t.mock.timers.tick(101);
  assert.deepEqual(errors,['Data channel failed Code RTC_DATA_CHANNEL_FAILED.']);
  assert.equal(session.departureTimers.size,0);
});

test('an unprepared guest can connect as soon as the host has game files', t => {
  const host = {peer:'host', slot:0, role:'host', prepared:false};
  const first = {peer:'first', slot:1, role:'guest', prepared:false};
  const late = {peer:'late', slot:2, role:'guest', prepared:false};
  for (const [local, expected] of [[host, [first.peer, late.peer]], [first, [host.peer]]]) {
    const session = new BrowserSession({baseURL:'https://example.test', iceServers:[]});
    Object.assign(session, {peer:local.peer, role:local.role});
    const connected = [];
    t.mock.method(session, 'createLink', peer => {
      connected.push(peer.peer);
      session.links.set(peer.peer, {peer:peer.peer, slot:peer.slot});
    });
    t.mock.method(session, 'refresh', () => {});
    session.updateRoster([host, first]);
    assert.deepEqual(connected, []);
    const readyHost = {...host, prepared:true};
    session.updateRoster([readyHost, first]);
    session.updateRoster([readyHost, first, late]);
    assert.deepEqual(connected, expected);
  }
});

test('peer failures distinguish route checks from encryption setup', () => {
  const session = new BrowserSession({baseURL:'https://example.test', iceServers:[]});
  const link = {pc:{connectionState:'failed', iceConnectionState:'failed'}, hasLocalCandidate:true};
  assert.equal(session.describePeerFailure(link).code, 'RTC_ICE_ROUTE_FAILED');
  link.hasLocalCandidate = false;
  link.iceErrorCodes = new Set([701]);
  assert.match(session.describePeerFailure(link).reason, /ICE failed before finding a local route/);
  link.pc.iceGatheringState = 'gathering';
  link.pc.sctp = {transport:{state:'failed'}};
  assert.equal(session.describePeerFailure(link).code, 'RTC_ICE_GATHERING_FAILED');
  link.pc.iceConnectionState = 'connected';
  assert.equal(session.describePeerFailure(link).code, 'RTC_DTLS_FAILED');
});

test('an early relay failure remains retryable after the failed connection closes', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const session = new BrowserSession({baseURL:'https://example.test', forceRelay:true, timeoutMs:100});
  Object.assign(session,{role:'guest',phase:'joining'});
  const link = {peer:'1'.repeat(32), reference:'c0719864', abort:new AbortController(), iceErrorCodes:new Set([701]), pc:{
    iceConnectionState:'failed', iceGatheringState:'gathering', localDescription:{type:'answer'},
    remoteDescription:{sdp:'v=0\r\na=candidate:1 1 UDP 123 192.0.2.42 3456 typ relay\r\n'},
    close(){this.iceConnectionState = 'closed';}
  }};
  session.links.set(link.peer,link);
  let failure;
  session.addEventListener('error', event => { failure = event.detail; });
  session.linkError(link, 'ICE failed while gathering.', 'RTC_ICE_GATHERING_FAILED');
  t.mock.timers.tick(101);
  assert.equal(session.state.phase, 'error');
  assert.equal(session.state.retryableRelayFailure, true);
  assert.equal(failure.code, 'RTC_ICE_GATHERING_FAILED');
  assert.match(failure.message, /Code RTC_ICE_GATHERING_FAILED\. Ref c0719864\./);
  assert.equal(failure.diagnostics.ice, 'failed');
  assert.equal(failure.diagnostics.gathering, 'gathering');
  assert.equal(failure.diagnostics.localDescription, true);
  assert.equal(failure.diagnostics.remoteCandidate, true);
  assert.deepEqual(failure.diagnostics.iceCodes, [701]);
  await session.close();
});

test('local preparation is offered only after a guest peer fails before the game is ready', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  for (const phase of ['selecting', 'ready']) {
    const session = new BrowserSession({baseURL:'https://example.test', preparation:{phase}, timeoutMs:100});
    const peer = {peer:'1'.repeat(32), role:'host', slot:0};
    Object.assign(session,{role:'guest',phase:'joining',peers:[peer]});
    const link = {peer:peer.peer, slot:0, abort:new AbortController(), pc:{close(){}}};
    session.links.set(peer.peer,link);
    assert.equal(session.state.gameTransferFailed, false);
    session.linkError(link, 'WebRTC stopped during the connection');
    assert.equal(session.state.gameTransferFailed, false);
    t.mock.timers.tick(101);
    assert.equal(session.state.phase, 'error');
    assert.equal(session.state.gameTransferFailed, phase === 'selecting');
    await session.close();
  }
});

test('a guest becomes host before preparation and keeps the room open for the remaining guest', t => {
  const peers = ['host', 'successor', 'wingmate'].map((peer, slot) => ({
    peer, slot, role:slot === 0 ? 'host' : 'guest', prepared:false
  }));
  const session = new BrowserSession({baseURL:'https://example.test', iceServers:[]});
  Object.assign(session, {role:'guest', peer:'successor', slot:1, peers, phase:'joining', room:'TEST'});
  session.peerErrorTimer = setTimeout(() => assert.fail('old host failure fired'), 10000);
  t.after(() => clearTimeout(session.peerErrorTimer));
  let changes = 0;
  session.addEventListener('host-changed', () => changes++);
  const next = [{...peers[1], role:'host', slot:0}, peers[2]];
  session.updateRoster(next);
  session.updateRoster(next);
  assert.equal(changes, 1);
  assert.equal(session.peerErrorTimer, null);
  assert.equal(session.phase, 'hosting');
  assert.equal(session.slot, 0);
  assert.deepEqual(session.setup.members.map(m => [m.peer,m.slot]), [['successor',0],['wingmate',2]]);
  assert.equal(session.links.size, 0);
});
