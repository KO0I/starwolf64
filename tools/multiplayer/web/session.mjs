import {receivePreparedGame, servePreparedGame} from './archive-channel.mjs';
import {WORLD_MAGIC,worldFrames,WorldReceiver} from './world-protocol.mjs';
import {encodeMessage, decodeMessage, GUEST_REMOVED_MESSAGE, LOUNGE_TIMEOUT_MS, VERSION} from './protocol.mjs';
import {DEFAULT_MATCH, validMatch, selectionProblem, assignSelection} from './catalog.mjs';

const MAX_BUFFER = 256 * 1024;

export class BrowserSession extends EventTarget {
  constructor({baseURL = location.origin, iceServers, forceRelay = false, preparation = null, timeoutMs = 15000} = {}) {
    super();
    this.baseURL = baseURL.replace(/\/$/, '');
    this.iceServers = iceServers;
    this.forceRelay = forceRelay;
    this.preparation = preparation;
    this.activity = {activity: 'logging-in', percent: null};
    this.activityTimer = null;
    this.sendingActivity = false;
    this.timeoutMs = timeoutMs;
    this.phase = 'idle';
    this.polling = false;
    this.role = this.room = this.slot = this.peer = this.token = null;
    this.peers = [];
    this.peerFailures = new Map();
    this.uplinks = new Map();
    this.links = new Map();
    this.error = null;
    this.gameTransferFailed = false;
    this.retryableRelayFailure = false;
    this.epoch = 0;
    this.abort = new AbortController();
    this.events = null;
    this.eventTimer = null;
    this.peerErrorTimer = null;
    this.departureTimers = new Map();
    this.lastTick = -1;
    this.setup = null;
    this.selectionRequests = new Map();
    this.lockedLoadouts = new Set();
  }

  get state() {
    return {
      phase: this.phase, role: this.role, room: this.room, slot: this.slot,
      peer: this.peer, peers: this.peers.map(p => ({...p})),
      connections: [...this.links.values()].map(link => ({peer: link.peer, slot: link.slot, state: link.state})),
      failures: [...this.peerFailures.values()],
      uplink: this.uplinks.size ? [...this.uplinks.values()].reduce((total, sample) =>
        total + (performance.now() - sample.at < 3000 ? sample.rate : 0), 0) : null,
      error: this.error, gameTransferFailed: this.gameTransferFailed,
      retryableRelayFailure: this.retryableRelayFailure, setup: this.setup ? structuredClone(this.setup) : null
    };
  }

  emit(name, detail) { this.dispatchEvent(new CustomEvent(name, {detail})); }
  changed() { this.emit('statechange', this.state); }

  async request(path, body, signal = this.abort.signal) {
    const response = await fetch(this.baseURL + path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: body === undefined ? undefined : {'Content-Type': 'application/json'},
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.any([signal, AbortSignal.timeout(this.timeoutMs)])
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || `Signaling failed (${response.status})`);
    return result;
  }

  async host(name) { return this.start('host', name); }
  async join(code, name) { return this.start('guest', name, code); }

  async start(role, name, code) {
    if (this.phase !== 'idle') throw new Error('Session has already been started');
    const epoch = ++this.epoch;
    this.phase = role === 'host' ? 'hosting' : 'joining';
    this.role = role;
    this.changed();
    try {
      if (this.iceServers === undefined) {
        const config = await this.request('/api/config');
        if (epoch !== this.epoch) return;
        if (config.protocol !== VERSION) throw new Error('Unsupported signaling protocol');
        this.iceServers = config.iceServers;
        this.forceRelay ||= config.iceTransportPolicy === 'relay';
      }
      const path = role === 'host' ? '/api/rooms' : `/api/rooms/${encodeURIComponent(code)}/join`;
      const prepared = this.preparation?.phase === 'ready';
      const result = await this.request(path, {name, prepared, polling:true});
      if (epoch !== this.epoch) return;
      this.room = result.room;
      this.peer = result.peer;
      this.slot = result.slot;
      this.token = result.token;
      this.peers = result.peers;
      if (role === 'host') this.setup = {revision:0, match:{...DEFAULT_MATCH}, members:result.peers.map(p => ({peer:p.peer, slot:p.slot, selection:null,status:'hacking',hue:0}))};
      this.polling = result.polling === true;
      // Allow a missed host heartbeat to trigger an election before abandoning the room.
      this.hostLeaseMs = result.hostLeaseMs ? result.hostLeaseMs + 3000 : 0;
      if (this.polling) void this.pollEvents(epoch);
      else this.openEvents(epoch);
      if (!prepared && this.preparation?.phase === 'ready') await this.reportPrepared();
      this.changed();
    } catch (error) {
      if (epoch !== this.epoch) return;
      if (role === 'guest' && error.message === 'room not found') {
        error = new Error('Room not found. Open the same lounge URL as the host and copy the code from their active room.');
      }
      this.fail(error.message);
      throw error;
    }
  }

  reportActivity(activity, percent = null) {
    if (!this.token || this.abort.signal.aborted || this.preparation?.phase === 'ready') return;
    if (this.activity.activity === activity && this.activity.percent === percent) return;
    this.activity = {activity, percent};
    if (!this.sendingActivity && this.activityTimer === null) void this.sendActivity();
  }

  async sendActivity() {
    this.activityTimer = null;
    if (this.abort.signal.aborted || this.preparation?.phase === 'ready') return;
    const latest = this.activity;
    this.sendingActivity = true;
    let retry = false;
    try {
      await this.request(`/api/rooms/${encodeURIComponent(this.room)}/activity`, {peer:this.peer, token:this.token, ...latest});
    } catch { retry = true; }
    this.sendingActivity = false;
    if (!this.abort.signal.aborted && this.preparation?.phase !== 'ready')
      this.activityTimer = setTimeout(() => {
        this.activityTimer = null;
        if (retry || latest !== this.activity) void this.sendActivity();
      }, retry ? 2000 : 300);
  }

  async kickGuest(target) {
    if (this.role !== 'host' || !this.token) throw Error('Only the host can remove a guest');
    await this.request(`/api/rooms/${encodeURIComponent(this.room)}/kick`, {peer:this.peer, token:this.token, target});
  }

  async reportPrepared() {
    if (this.polling || !this.token || this.abort.signal.aborted || this.preparation?.phase !== 'ready') return;
    await this.request(`/api/rooms/${encodeURIComponent(this.room)}/prepared`, {peer:this.peer, token:this.token});
  }

  async pollEvents(epoch) {
    let ack = 0;
    let roster;
    let lastSuccess = Date.now();
    const poll = async () => {
      if (epoch !== this.epoch) return;
      try {
        const result = await this.request(`/api/rooms/${encodeURIComponent(this.room)}/poll`, {
          peer: this.peer, token: this.token, ack, uplink: this.state.uplink,
          prepared: this.preparation?.phase === 'ready'
        });
        if (epoch !== this.epoch) return;
        const nextRoster = JSON.stringify([result.peers, result.failures]);
        if (nextRoster !== roster) {
          this.updateRoster(result.peers, result.failures);
          roster = nextRoster;
        }
        for (const signal of result.signals) {
          if (signal.id <= ack) continue;
          this.receiveSignal(signal);
          ack = signal.id;
        }
        lastSuccess = Date.now();
      } catch (error) {
        if (epoch !== this.epoch) return;
        if (error.message === 'Host connection timed out') {
          this.markPeerFailure(this.peers.find(peer => peer.role === 'host')?.peer, error.message);
          return this.fail(error.message);
        }
        if (error.message === GUEST_REMOVED_MESSAGE) return this.fail(error.message);
        if (error.message === 'room not found') return void this.finish('closed');
        if (error.message === 'auth failed') return this.fail('Your room membership expired. Join again with the current room code.');
        if (Date.now() - lastSuccess >= LOUNGE_TIMEOUT_MS) return this.fail('Could not reach the Lounge for ten minutes. Rejoin with the room code.');
      }
      if (epoch === this.epoch) this.eventTimer = setTimeout(poll, 1000);
    };
    await poll();
  }

  openEvents(epoch) {
    const query = new URLSearchParams({peer: this.peer, token: this.token});
    const events = new EventSource(`${this.baseURL}/api/rooms/${encodeURIComponent(this.room)}/events?${query}`);
    this.events = events;
    const arm = () => {
      clearTimeout(this.eventTimer);
      this.eventTimer = setTimeout(() => {
        if (epoch === this.epoch) this.fail('Lost the room connection. Rejoin with the code, or create a new room.');
      }, Math.max(this.timeoutMs, 45000));
    };
    arm();
    events.onopen = () => {
      if (epoch === this.epoch) {
        clearTimeout(this.eventTimer);
        this.eventTimer = null;
      }
    };
    events.onerror = () => {
      if (epoch !== this.epoch) return;
      if (events.readyState === EventSource.CLOSED) this.fail('The room connection ended. Rejoin with the code, or create a new room.');
      else if (this.eventTimer === null) arm();
    };
    events.addEventListener('roster', event => {
      if (epoch !== this.epoch) return;
      try { const {peers, failures} = JSON.parse(event.data); this.updateRoster(peers, failures); }
      catch (error) { this.fail(error.message); }
    });
    events.addEventListener('signal', event => {
      if (epoch !== this.epoch) return;
      try { this.receiveSignal(JSON.parse(event.data)); }
      catch (error) { this.fail(error.message); }
    });
    events.addEventListener('room-closed', event => {
      if (epoch !== this.epoch) return;
      const {reason} = JSON.parse(event.data);
      if (reason === 'guest removed') return this.fail(GUEST_REMOVED_MESSAGE);
      if (reason === 'host disconnected') {
        const message = 'Host connection timed out';
        this.markPeerFailure(this.peers.find(peer => peer.role === 'host')?.peer, message);
        this.fail(message);
      } else void this.finish('closed');
    });
  }

  markPeerFailure(id, message) {
    const peer = this.peers.find(member => member.peer === id);
    if (peer) this.peerFailures.set(id, {...peer, failure:message});
  }

  updateRoster(peers, failures = []) {
    if (!Array.isArray(peers)) throw new Error('Invalid room roster');
    const failed = new Set(failures.map(peer => peer.peer));
    for (const [id, peer] of this.peerFailures) {
      if ((!failed.has(id) && !peers.some(member => member.peer === id)) ||
          peers.some(member => member.slot === peer.slot && member.peer !== id)) this.peerFailures.delete(id);
    }
    for (const peer of failures) this.peerFailures.set(peer.peer, peer);
    const previousHost = this.peers.find(peer => peer.role === 'host');
    const host = peers.find(peer => peer.role === 'host');
    const self = peers.find(peer => peer.peer === this.peer);
    if (self && host && previousHost && previousHost.peer !== host.peer) {
      // Only the signaling roster can transfer authority. Retire the old host's links first.
      clearTimeout(this.peerErrorTimer);
      this.peerErrorTimer = null;
      for (const link of this.links.values()) this.removeLink(link);
      this.lockedLoadouts.clear();
      this.lastTick = -1;
      this.role = self.role;
      this.slot = self.slot;
      this.phase = self.role === 'host' ? 'hosting' : 'joining';
      if (self.role === 'host') {
        const previous = this.setup;
        this.setup = {
          revision: (previous?.revision ?? 0) + 1,
          match: previous?.match ?? {...DEFAULT_MATCH},
          members: peers.map(peer => {
            const member = previous?.members.find(item => item.peer === peer.peer);
            return member ? {...member, slot:peer.slot} :
              {peer:peer.peer, slot:peer.slot, selection:null, status:'hacking', hue:0};
          }).sort((a,b) => a.slot - b.slot)
        };
      } else {
        this.setup = null;
      }
      this.emit('host-changed', {host});
    }
    this.peers = peers;
    for(const [peer,timer] of this.departureTimers){if(!peers.some(member=>member.peer===peer)){clearTimeout(timer);this.departureTimers.delete(peer);}}
    const wanted = host && host.prepared !== false
      ? peers.filter(peer => peer.peer !== this.peer && (this.role === 'host' || peer === host))
      : [];
    for (const link of this.links.values()) {
      if (!wanted.some(p => p.peer === link.peer && p.slot === link.slot)) this.removeLink(link);
    }
    for (const peer of wanted) {
      if (this.peerErrorTimer === null && !this.peerFailures.has(peer.peer) && !this.departureTimers.has(peer.peer) && !this.links.has(peer.peer)) this.createLink(peer);
    }
    if (this.role === 'host') this.syncSetupRoster();
    this.refresh();
  }

  createLink(peer) {
    clearTimeout(this.departureTimers.get(peer.peer));this.departureTimers.delete(peer.peer);
    const pc = new RTCPeerConnection({iceServers: this.iceServers, iceTransportPolicy: this.forceRelay ? 'relay' : 'all'});
    const link = {peer: peer.peer, slot: peer.slot, pc, reference: crypto.randomUUID().slice(0, 8), startedAt:performance.now(), control: null, stateChannel: null, state: 'connecting', hello: false, lastSeq: -1, pendingIce: [], chain: Promise.resolve(), timer: null, closed: false, abort: new AbortController()};
    this.links.set(link.peer, link);
    link.timer = setTimeout(() => this.linkError(link, this.connectionFailure(link, 'Connection timed out.'), 'RTC_HANDSHAKE_TIMEOUT'), LOUNGE_TIMEOUT_MS);
    pc.onicecandidate = event => {
      if (event.candidate) {
        link.hasLocalCandidate = true;
        if (event.candidate.type === 'relay') link.hasRelayCandidate = true;
      }
      if (!link.closed) this.sendSignal(link, {type: 'ice', candidate: event.candidate ? event.candidate.toJSON() : null}).catch(error => this.linkError(link, error.message, 'RTC_SIGNALING_FAILED'));
    };
    pc.onicecandidateerror = event => {
      const codes = link.iceErrorCodes ??= new Set();
      if (codes.size < 8 && Number.isInteger(event.errorCode)) codes.add(event.errorCode);
    };
    pc.onconnectionstatechange = () => {
      if (link.closed) return;
      if (pc.connectionState === 'failed' || pc.connectionState === 'closed') {
        const {reason, code} = this.describePeerFailure(link);
        this.transportError(link, this.connectionFailure(link, reason), code);
      } else this.refresh();
    };
    pc.ondatachannel = event => {
      if (link.closed) { event.channel.close(); return; }
      if (this.role !== 'guest') return this.linkError(link, 'Unexpected data channel');
      this.attachChannel(link, event.channel);
    };
    if (this.role === 'host') {
      this.attachChannel(link, pc.createDataChannel('control', {ordered: true}));
      this.attachChannel(link, pc.createDataChannel('state', {ordered: false, maxRetransmits: 0}));
      this.attachChannel(link, pc.createDataChannel('archives', {ordered:true}));
      this.offer(link).catch(error => this.linkError(link, error.message, 'RTC_SIGNALING_FAILED'));
    }
    return link;
  }

  connectionFailure(link, reason) {
    const preparing = this.role === 'guest' && this.preparation?.phase !== 'ready';
    const percent = link.archiveProgress;
    const stage = !preparing ? 'Lost the peer connection.' :
      percent === 100 ? 'Lost the connection while verifying the downloaded game files.' :
      Number.isInteger(percent) ? `Lost the connection while downloading the game (${percent}% received).` :
      'Could not connect to the host to download the game.';
    const relay = this.forceRelay && !link.hasLocalCandidate && link.pc.iceGatheringState === 'complete'
      ? ' The browser could not obtain an address from the relay.' : '';
    return stage + ' ' + reason + relay;
  }

  describePeerFailure(link) {
    const {pc} = link;
    if (pc.connectionState === 'closed')
      return {code:'RTC_CONNECTION_CLOSED', reason:'The browser closed the peer connection.'};
    if (pc.iceConnectionState === 'failed') {
      if (link.hasLocalCandidate)
        return {code:'RTC_ICE_ROUTE_FAILED', reason:'ICE could not establish a working route between the browsers.'};
      if (pc.iceGatheringState === 'gathering')
        return {code:'RTC_ICE_GATHERING_FAILED', reason:'ICE failed while the browser was still gathering connection addresses.'};
      return {code:this.forceRelay ? 'RTC_RELAY_UNAVAILABLE' : 'RTC_ICE_ROUTE_FAILED',
        reason:'ICE failed before finding a local route.'};
    }
    if (pc.sctp?.transport?.state === 'failed')
      return {code:'RTC_DTLS_FAILED', reason:'The secure WebRTC handshake (DTLS) failed.'};
    return {code:'RTC_TRANSPORT_FAILED', reason:'The browser reported a WebRTC transport failure.'};
  }

  peerDiagnostic(link, outcome, code) {
    const {pc} = link;
    return {
      reference: link.reference, outcome, code,
      connection: pc.connectionState, ice: pc.iceConnectionState, gathering: pc.iceGatheringState,
      dtls: pc.sctp?.transport?.state, sctp: pc.sctp?.state,
      relayOnly: this.forceRelay, localCandidate: Boolean(link.hasLocalCandidate),
      relayCandidate: Boolean(link.hasRelayCandidate),
      remoteCandidate: Boolean(link.hasRemoteCandidate) || /(?:^|\r?\n)a=candidate:/.test(pc.remoteDescription?.sdp || ''),
      localDescription: Boolean(pc.localDescription), remoteDescription: Boolean(pc.remoteDescription),
      archives: link.archives?.readyState, percent: link.archiveProgress,
      elapsedMs: Number.isFinite(link.startedAt) ? Math.round(performance.now() - link.startedAt) : undefined,
      iceCodes: [...(link.iceErrorCodes || [])]
    };
  }

  reportPeerDiagnostic(link, diagnostics) {
    if (!this.token || this.abort.signal.aborted || !diagnostics.reference) return;
    void this.request(`/api/rooms/${encodeURIComponent(this.room)}/peer-diagnostic`, {
      peer: this.peer, token: this.token, target:link.peer, ...diagnostics
    }, AbortSignal.timeout(5000)).catch(() => {});
  }

  peerError(link, message, code) {
    const diagnostics = this.peerDiagnostic(link, 'failed', code);
    this.reportPeerDiagnostic(link, diagnostics);
    const reference = diagnostics.reference ? ' Ref ' + diagnostics.reference + '.' : '';
    return {message: message + ' Code ' + code + '.' + reference, code, diagnostics};
  }

  channelFailure(link, channel, reason) {
    if (this.role !== 'guest' || this.preparation?.phase === 'ready') return 'Data channel ' + reason;
    return this.connectionFailure(link, 'The ' + channel.label + ' data channel ' + reason + '.');
  }

  async offer(link) {
    const offer = await link.pc.createOffer();
    if (link.closed) return;
    await link.pc.setLocalDescription(offer);
    if (!link.closed) await this.sendSignal(link, {type: 'offer', sdp: link.pc.localDescription.sdp});
  }

  async sendSignal(link, data) {
    if (link.closed || !this.token) return;
    await this.request(`/api/rooms/${encodeURIComponent(this.room)}/signal`, {peer: this.peer, token: this.token, to: link.peer, data}, AbortSignal.any([this.abort.signal, link.abort.signal]));
  }

  receiveSignal({from, data}) {
    const link = this.links.get(from);
    if (!link || !data || link.closed) return;
    link.chain = link.chain.then(async () => {
      if (link.closed) return;
      if (data.type === 'ice') {
        if (data.candidate === null) return;
        link.hasRemoteCandidate = true;
        if (link.pc.remoteDescription) await link.pc.addIceCandidate(data.candidate);
        else if (link.pendingIce.length < 256) link.pendingIce.push(data.candidate);
        else throw new Error('Too many queued ICE candidates');
        return;
      }
      const expected = this.role === 'host' ? 'answer' : 'offer';
      if (data.type !== expected || typeof data.sdp !== 'string') throw new Error('Unexpected signaling message');
      await link.pc.setRemoteDescription({type: data.type, sdp: data.sdp});
      for (const candidate of link.pendingIce.splice(0)) await link.pc.addIceCandidate(candidate);
      if (data.type === 'offer') {
        const answer = await link.pc.createAnswer();
        await link.pc.setLocalDescription(answer);
        if (!link.closed) await this.sendSignal(link, {type: 'answer', sdp: link.pc.localDescription.sdp});
      }
    }).catch(error => this.linkError(link, error.message, 'RTC_SIGNALING_FAILED'));
  }

  attachChannel(link, channel) {
    if (channel.label === 'archives' && !link.archives) {
      link.archives = channel;
      const signal = link.abort.signal;
      const transfer = this.role === 'host'
        ? servePreparedGame(channel, this.preparation, signal, rate => {
          if (rate === null) this.uplinks.delete(link.peer);
          else if (!signal.aborted) this.uplinks.set(link.peer, {rate, at:performance.now()});
          this.changed();
        })
        : receivePreparedGame(channel, this.preparation, signal, (message, percent) => {
          link.archiveProgress = percent;
          this.reportActivity('synchronizing', percent);
          this.emit('transfer', {message});
        });
      transfer.catch(error => {
        if (!signal.aborted) this.linkError(link, error.message, 'GAME_TRANSFER_FAILED');
      });
      return;
    }
    if (channel.label === 'control' && !link.control) link.control = channel;
    else if (channel.label === 'state' && !link.stateChannel) link.stateChannel = channel;
    else { channel.close(); return this.linkError(link, 'Unexpected data channel'); }
    channel.binaryType = 'arraybuffer';
    channel.onopen = () => {
      if (link.closed) return;
      if (channel === link.control) this.sendControl(link, {type: 'hello', version: VERSION});
      this.refresh();
    };
    channel.onclose = () => { if (!link.closed) this.transportError(link, this.channelFailure(link, channel, 'closed'), 'RTC_CONNECTION_CLOSED'); };
    channel.onerror = () => { if (!link.closed) this.transportError(link, this.channelFailure(link, channel, 'failed'), 'RTC_DATA_CHANNEL_FAILED'); };
    channel.onmessage = event => {
      if (link.closed) return;
      try {
        if (event.data instanceof ArrayBuffer && event.data.byteLength>=4 && new DataView(event.data).getUint32(0,true)===WORLD_MAGIC) {
          if(this.role!=='guest'||!link.hello)throw Error('Unexpected scene sender');
          const receiver=channel===link.control?(link.baselineReceiver??=new WorldReceiver()):(link.worldReceiver??=new WorldReceiver());
          const image=receiver.accept(event.data);
          if(image)this.emit('world',{peer:link.peer,reliable:channel===link.control,...image});
          return;
        }
        const message = decodeMessage(event.data);
        if (message.type === 'stage') {
          if (this.role !== 'guest' || channel !== link.control || !link.hello) throw Error('Unexpected stage sender');
          this.emit('stage', {peer:link.peer, slot:link.slot, message});
          return;
        }
        if(message.type==='game') {
          if(channel!==link.control||!link.hello)throw Error('Unexpected game control');
          const allowed=this.role==='host'?['ready','baseline-ack']:['start','active','end'];
          if(!allowed.includes(message.op))throw Error('Invalid game control sender');
          this.emit('game',{peer:link.peer,slot:link.slot,message});return;
        }
        if (channel === link.stateChannel && !link.hello) return;
        if (channel === link.control && message.type === 'hello') {
          link.hello = true;
          this.refresh();
          if (this.role === 'host') this.sendControl(link, {type:'room-state', version:VERSION, setup:this.setup});
        } else if (channel === link.control && this.role === 'host' && link.hello && message.type === 'pilot-status') {
          this.acceptStatus(link.peer,message.status,message.hue);
        } else if (channel === link.control && this.role === 'host' && link.hello && message.type === 'select-loadout') {
          let error = null;
          try { this.acceptSelection(link.peer, message.selection); }
          catch (problem) { error = problem.message.slice(0,160); }
          this.sendControl(link, {type:'selection-result', version:VERSION, request:message.request, error});
        } else if (channel === link.control && this.role === 'guest' && link.hello && message.type === 'room-state') {
          if (!message.setup.members.some(member => member.peer === this.peer && member.slot === this.slot) ||
              !message.setup.members.some(member => member.peer === link.peer && member.slot === 0)) throw new Error('Room setup does not match this session');
          if (!this.setup || message.setup.revision > this.setup.revision) {
            const previous=this.setup?.members.find(member=>member.peer===this.peer)?.selection;
            this.setup = message.setup;
            if(previous && !this.setup.members.find(member=>member.peer===this.peer)?.selection)
              this.emit('selection-withdrawn',{peer:this.peer});
            this.changed();
          }
        } else if (channel === link.control && this.role === 'guest' && link.hello && message.type === 'selection-result') {
          const pending = this.selectionRequests.get(message.request);
          if (pending) {
            clearTimeout(pending.timer);
            this.selectionRequests.delete(message.request);
            if (message.error) pending.reject(new Error(message.error));
            else {
              const selection = this.setup?.members.find(member => member.peer === this.peer)?.selection;
              if (selection) pending.resolve(structuredClone(selection));
              else pending.reject(new Error('Host did not confirm a pilot selection'));
            }
          }
        } else if (channel === link.control && this.role === 'host' && link.hello && message.type === 'input') {
          if (message.slot !== link.slot) throw new Error('Input slot does not match peer');
          if (message.seq > link.lastSeq) {
            link.lastSeq = message.seq;
            this.emit('input', {peer: link.peer, slot: link.slot, message});
          }
        } else if (channel === link.stateChannel && this.role === 'guest' && link.hello && message.type === 'snapshot') {
          if (message.tick > this.lastTick) {
            this.lastTick = message.tick;
            this.emit('snapshot', message);
          }
        } else throw new Error('Unexpected data channel message');
      } catch (error) { this.linkError(link, error.message); }
    };
  }

  syncSetupRoster() {
    if (!this.setup) return;
    const members = this.peers.map(peer => this.setup.members.find(member=>member.peer===peer.peer && member.slot===peer.slot) ??
      {peer:peer.peer,slot:peer.slot,selection:null,status:'hacking',hue:0}).sort((a,b)=>a.slot-b.slot);
    if (JSON.stringify(members) !== JSON.stringify(this.setup.members)) {
      this.setup = {...this.setup, revision:this.setup.revision+1, members};
      this.broadcastSetup();
    }
  }

  broadcastSetup() {
    for (const link of this.links.values()) {
      if (link.hello) this.sendControl(link, {type:'room-state', version:VERSION, setup:this.setup});
    }
    this.changed();
  }

  acceptStatus(peer,status,hue) {
    if(this.lockedLoadouts.has(peer))return;
    if(!['hacking','signing-in'].includes(status)||!Number.isInteger(hue)||hue<0||hue>7)throw Error('Invalid pilot status');
    const member=this.setup?.members.find(item=>item.peer===peer);
    if(!member)throw Error('This player is no longer in the room');
    if(member.status===status && member.hue===hue && member.selection===null)return;
    this.setup={...this.setup,revision:this.setup.revision+1,members:this.setup.members.map(item=>item.peer===peer?{...item,status,hue,selection:null}:item)};
    if(member.selection)this.emit('selection-withdrawn',{peer});
    this.broadcastSetup();
  }
  updatePilotStatus(status,hue) {
    if(!this.setup || !['hosting','connected'].includes(this.phase))return false;
    if(this.role==='host'){this.acceptStatus(this.peer,status,hue);return true;}
    const link=[...this.links.values()].find(item=>item.state==='connected');
    return Boolean(link && this.sendControl(link,{type:'pilot-status',version:VERSION,status,hue}));
  }

  acceptSelection(peer, request) {
    if(this.lockedLoadouts.has(peer))throw Error("Your loadout is locked for this match.");
    const member = this.setup?.members.find(member => member.peer === peer);
    if (!member) throw new Error('This player is no longer in the room');
    if(member.status==='hacking')throw Error('Prepare your game before confirming a pilot.');
    const others = this.setup.members.filter(member => member.peer !== peer).map(member => member.selection);
    const selection = assignSelection(request, member.selection, others, this.setup.match);
    this.setup = {
      ...this.setup, revision:this.setup.revision+1,
      members:this.setup.members.map(member => member.peer === peer ? {...member, selection,status:'confirmed',hue:selection.hue} : member)
    };
    if(member.selection && JSON.stringify(member.selection)!==JSON.stringify(selection))this.emit('selection-withdrawn',{peer});
    this.broadcastSetup();
    return structuredClone(selection);
  }

  async selectLoadout(selection) {
    if (!this.setup || !['hosting','connected'].includes(this.phase)) throw new Error('Connect to the host before choosing a pilot');
    const problem = selectionProblem(selection, this.setup.match);
    if (problem) throw new Error(problem);
    if (this.role === 'host') return this.acceptSelection(this.peer, selection);
    const link = [...this.links.values()].find(link => link.state === 'connected');
    if (!link) throw new Error('Host connection is not ready');
    if (this.selectionRequests.size >= 8) throw new Error('Wait for the host to confirm your selection');
    const request = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2,'0')).join('');
    return new Promise((resolve,reject) => {
      const timer = setTimeout(() => {
        this.selectionRequests.delete(request);
        reject(new Error('Pilot confirmation timed out'));
      },this.timeoutMs);
      this.selectionRequests.set(request,{resolve,reject,timer});
      try {
        if (!this.sendControl(link,{type:'select-loadout',version:VERSION,request,selection})) throw new Error('Host connection is not ready');
      } catch(error) {
        clearTimeout(timer);
        this.selectionRequests.delete(request);
        reject(error);
      }
    });
  }

  async setName(name) {
    if (!this.room || !this.token || !name.trim() || name.length > 32) throw new Error('Enter a name of 1 to 32 characters');
    this.nameUpdates = (this.nameUpdates || Promise.resolve()).catch(() => {}).then(() =>
      this.request(`/api/rooms/${encodeURIComponent(this.room)}/name`, {peer:this.peer,token:this.token,name:name.trim()}));
    return this.nameUpdates;
  }

  async configureMatch(match) {
    if(this.lockedLoadouts.size)throw Error("Match settings are locked while players are flying.");
    if (this.role !== 'host' || !this.setup || !['hosting','connected'].includes(this.phase)) throw new Error('Only the active host can choose the match');
    if (!validMatch(match)) throw new Error('Choose an existing map and its supported match type');
    this.setup = {
      revision:this.setup.revision+1, match:structuredClone(match),
      members:this.setup.members.map(member => {
        const selected = member.selection;
        const invalid = selected && selectionProblem({pilot:selected.pilot,vehicle:selected.vehicle,hue:selected.hue},match);
        if(invalid)this.emit('selection-withdrawn',{peer:member.peer});
        return invalid?{...member,selection:null,status:'signing-in'}:member;
      })
    };
    this.broadcastSetup();
  }

  rejectSelections(reason) {
    for (const pending of this.selectionRequests.values()) {
      clearTimeout(pending.timer);
      pending.reject(new Error(reason));
    }
    this.selectionRequests.clear();
  }

  sendControl(link, message) {
    if (link.closed || link.control?.readyState !== 'open') return false;
    const frame = encodeMessage(message);
    if (link.control.bufferedAmount + frame.byteLength > MAX_BUFFER) {
      this.linkError(link, 'Control channel buffer exceeded');
      return false;
    }
    link.control.send(frame);
    return true;
  }

  sendGame(link, data) {return this.sendControl(link,{...data,type:'game',version:VERSION});}
  sendStage(link, data) {return this.sendControl(link,{...data,type:'stage',version:VERSION});}
  expectWorld(link, match, epoch) {
    link.baselineReceiver = new WorldReceiver(match, epoch);
    link.worldReceiver = new WorldReceiver(match, epoch);
  }

  async sendWorld(link, bytes, reliable=false, current=()=>true) {
    const channel=reliable?link.control:link.stateChannel;
    if(!current()||link.closed||link.state!=='connected'||channel?.readyState!=='open')return false;
    const frames=worldFrames(bytes), size=frames.reduce((n,a)=>n+a.byteLength,0);
    if(!reliable) {
      if(channel.bufferedAmount+size>MAX_BUFFER)return false;
      for(const frame of frames)channel.send(frame);
      return true;
    }
    const end=Date.now()+this.timeoutMs;
    for(const frame of frames) {
      while(channel.bufferedAmount+frame.byteLength>MAX_BUFFER) {
        if(!current())return false;
        if(link.closed||channel.readyState!=='open'||Date.now()>end)throw Error('Scene transfer timed out');
        await new Promise(resolve=>setTimeout(resolve,20));
      }
      if(!current())return false;
      if(link.closed)throw Error('Peer left during transfer');
      channel.send(frame);
    }
    return true;
  }

  sendInput(input) {
    if (this.role !== 'guest') throw new Error('Only guests can send input');
    const message = {...input, type: 'input', version: VERSION, slot: this.slot};
    encodeMessage(message);
    const link = [...this.links.values()].find(item => item.state === 'connected');
    if (!link || !this.sendControl(link, message)) throw new Error('Host connection is not ready');
  }

  publishSnapshot(snapshot) {
    if (this.role !== 'host') throw new Error('Only the host can publish snapshots');
    const frame = encodeMessage({...snapshot, type: 'snapshot', version: VERSION});
    for (const link of this.links.values()) {
      const channel = link.stateChannel;
      if (link.state === 'connected' && channel?.readyState === 'open' && channel.bufferedAmount + frame.byteLength <= MAX_BUFFER) channel.send(frame);
    }
  }

  refresh() {
    if (this.phase === 'closed' || this.phase === 'error') return;
    for (const link of this.links.values()) {
      const wasConnected = link.state === 'connected';
      const connected = link.pc.connectionState === 'connected' && link.hello && link.control?.readyState === 'open' && link.stateChannel?.readyState === 'open';
      link.state = connected ? 'connected' : 'connecting';
      if (connected) {
        clearTimeout(link.timer);
        if (!wasConnected) this.reportPeerDiagnostic(link, this.peerDiagnostic(link, 'connected'));
      }
      else if (wasConnected) link.timer = setTimeout(() => this.linkError(link, this.connectionFailure(link, 'Reconnection timed out.'), 'RTC_RECONNECT_TIMEOUT'), LOUNGE_TIMEOUT_MS);
    }
    const connected = [...this.links.values()].some(link => link.state === 'connected');
    if (this.role === 'host') this.phase = connected ? 'connected' : 'hosting';
    else this.phase = connected ? 'connected' : 'joining';
    this.changed();
  }

  closeTransport(link) {
    link.control?.close();
    link.stateChannel?.close();
    link.archives?.close();
    link.pc.close();
  }

  removeLink(link, closeTransport = true) {
    if (link.closed) return;
    link.closed = true;
    clearTimeout(link.timer);
    link.abort.abort();
    if (this.role === 'guest') this.rejectSelections('Host connection ended before confirming the pilot');
    this.emit('peer-left',{peer:link.peer,slot:link.slot});
    this.lockedLoadouts.delete(link.peer);
    this.links.delete(link.peer);
    if(this.role==='host' && this.setup){
      this.setup={...this.setup,revision:this.setup.revision+1,members:this.setup.members.map(member=>
        member.peer===link.peer?{...member,selection:null,status:'hacking',hue:0}:member)};
      this.broadcastSetup();
    }
    if (closeTransport) this.closeTransport(link);
  }

  transportError(link, message, code) {
    if(link.closed)return;
    if(this.role!=='host')return this.linkError(link,message,code);
    const detail = this.peerError(link, message, code);
    this.removeLink(link);
    this.refresh();
    const timer=setTimeout(()=>{
      this.departureTimers.delete(link.peer);
      if(this.peers.some(peer=>peer.peer===link.peer)&&!this.links.has(link.peer)) {
        this.markPeerFailure(link.peer,detail.message);
        this.emit('error',detail);
        this.changed();
      }
    },this.timeoutMs);
    this.departureTimers.set(link.peer,timer);
  }

  linkError(link, message, code = 'RTC_PEER_FAILED') {
    if (link.closed) return;
    const detail = this.peerError(link, message, code);
    const retryable = this.forceRelay && !link.hello && !link.hasLocalCandidate &&
      link.pc.iceConnectionState === 'failed' && link.pc.iceGatheringState === 'gathering';
    this.removeLink(link);
    if (this.role === 'guest') {
      // Room notices and RTC closure can arrive in either order.
      this.phase = 'joining';
      this.peerErrorTimer = setTimeout(() => {
        this.peerErrorTimer = null;
        this.markPeerFailure(link.peer,detail.message);
        this.gameTransferFailed = this.preparation?.phase !== 'ready';
        this.retryableRelayFailure = retryable;
        this.fail(detail.message, detail);
      }, this.polling ? Math.max(this.timeoutMs, this.hostLeaseMs ?? 0) : this.timeoutMs);
      this.changed();
    } else {
      this.markPeerFailure(link.peer,detail.message);
      this.emit('error',detail);
      this.refresh();
    }
  }

  fail(message, detail) {
    this.error = message || 'Connection failed';
    this.emit('error', detail || {message: this.error});
    void this.finish('error');
  }

  async close() { await this.finish('closed'); }

  finish(phase) {
    return this.finishing ??= this.leaveRoom(phase);
  }

  async leaveRoom(phase) {
    if (this.phase === 'closed' || this.phase === 'error') return;
    const room = this.room, peer = this.peer, token = this.token;
    ++this.epoch;
    this.abort.abort();
    clearTimeout(this.activityTimer);
    this.rejectSelections('Room connection ended');
    this.events?.close();
    this.events = null;
    clearTimeout(this.eventTimer);
    clearTimeout(this.peerErrorTimer);
    this.peerErrorTimer = null;
    for(const timer of this.departureTimers.values())clearTimeout(timer);
    this.departureTimers.clear();
    const links = [...this.links.values()];
    for (const link of links) this.removeLink(link, false);
    this.token = null;
    this.phase = phase;
    this.changed();
    try {
      if (room && peer && token) await this.request(`/api/rooms/${encodeURIComponent(room)}/leave`, {peer, token, failed:phase === 'error', failure:this.error}, AbortSignal.timeout(this.timeoutMs));
    } catch { /* The server also removes disconnected peers after its grace period. */ }
    finally {
      // Notify the room before closing channels so an intentional departure is unambiguous.
      for (const link of links) this.closeTransport(link);
    }
  }

  async getDiagnostics() {
    const connections = await Promise.all([...this.links.values()].map(async link => {
      const stats = await link.pc.getStats();
      const channels = [];
      let pair;
      for (const item of stats.values()) {
        if (item.type === 'data-channel') channels.push({label: item.label, state: item.state, messagesSent: item.messagesSent, messagesReceived: item.messagesReceived, bytesSent: item.bytesSent, bytesReceived: item.bytesReceived});
        if (item.type === 'transport' && item.selectedCandidatePairId) pair = stats.get(item.selectedCandidatePairId);
      }
      if (!pair) for (const item of stats.values()) if (item.type === 'candidate-pair' && item.selected) pair = item;
      const local = pair && stats.get(pair.localCandidateId);
      const remote = pair && stats.get(pair.remoteCandidateId);
      const selectedCandidatePair = pair ? {
        state: pair.state,
        local: local ? {candidateType: local.candidateType, protocol: local.protocol, relayProtocol: local.relayProtocol} : null,
        remote: remote ? {candidateType: remote.candidateType, protocol: remote.protocol} : null
      } : null;
      return {peer: link.peer, slot: link.slot, state: link.state, channels, selectedCandidatePair};
    }));
    return {connections};
  }
}
