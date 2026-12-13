import {preparation,mountPreparation} from '../../shared/preparation.mjs';
import {RadioRain} from './radio-rain.mjs';
import './setup-controls.mjs';
import {NetworkGame} from './game.mjs';
import {ShipPreview} from './ship-preview.mjs';
import {BrowserSession} from './session.mjs';
import {testRelays} from './relay-test.mjs';
import {PILOTS, VEHICLES, HUES, STAGES, DEFAULT_MATCH, pilotById, vehicleById, hueById, crewName, campaignVehicle} from './catalog.mjs';

const $ = id => document.getElementById(id);
const proof = window.STARWOLF_MP_PROOF = {inputs:[], snapshots:[], errors:[]};
const lastInputs = new Map();
const rosterViews = new Map();
const shipPreview = window.STARWOLF_SHIP_PREVIEW = new ShipPreview($('ship-preview'),$('ship-preview-caption'));
let session, inputSequence = 0, snapshotTick = 0, draftSelection, draftMatch;
let selectionBusy = false, matchBusy = false, launching = false;
let transferMessage = '';
let autoName = 'Wolf', customName = false, requestedName = null;
let presenceKey=null,presenceTransport=null,disposed=false;

function syncPilotName(pilot,publish=false) {
  const field = $('name');
  if (!customName && field.value.trim() && field.value !== autoName) customName = true;
  if (!customName) field.value = autoName = pilot.name;
  const name = field.value.trim() || pilot.name;
  const current = session;
  if(!publish)return;
  if (!current.room || !current.token || ['closed','error'].includes(current.phase)) return;
  if (current.peers.find(peer => peer.peer === current.peer)?.name === name || requestedName === name) return;
  requestedName = name;
  current.setName(name).catch(error => { if(session === current && !['closed','error'].includes(current.phase)) notice(error.message); });
}
$('name').addEventListener('input', () => { customName = Boolean($('name').value.trim()); });
$('name').addEventListener('change', () => {
  if (session?.state.setup) syncPilotName(pilotById(draftSelection.pilot),customName);
});

function record(list,value) { list.push(value); if (list.length > 100) list.shift(); }
function notice(message, diagnostics) {
  $('notice').textContent = message;
  $('notice').hidden = !message;
  const details = $('notice-details');
  details.hidden = !diagnostics;
  details.open = false;
  if (!diagnostics) {
    $('notice-diagnostics').textContent = '';
    return;
  }
  const available = value => value ?? 'Unavailable';
  const yesNo = value => value ? 'Yes' : 'No';
  const rows = [
    ['Error code', diagnostics.code],
    ['Reference', diagnostics.reference],
    ['Elapsed', Number.isInteger(diagnostics.elapsedMs) ? Math.round(diagnostics.elapsedMs / 1000) + ' seconds' : undefined],
    ['Route policy', diagnostics.relayOnly ? 'TURN relay only' : 'Direct or relay'],
    ['Connection', diagnostics.connection],
    ['ICE state', diagnostics.ice],
    ['ICE gathering', diagnostics.gathering],
    ['Local candidate obtained', yesNo(diagnostics.localCandidate)],
    ['Relay candidate obtained', yesNo(diagnostics.relayCandidate)],
    ['Peer route received', yesNo(diagnostics.remoteCandidate)],
    ['Local offer or answer set', yesNo(diagnostics.localDescription)],
    ['Peer offer or answer received', yesNo(diagnostics.remoteDescription)],
    ['DTLS encryption', diagnostics.dtls],
    ['SCTP data transport', diagnostics.sctp],
    ['Archive channel', diagnostics.archives],
    ['Download progress', Number.isInteger(diagnostics.percent) ? diagnostics.percent + '%' : 'No bytes reported'],
    ['Native ICE error codes', diagnostics.iceCodes.length ? diagnostics.iceCodes.join(', ') : 'None reported']
  ];
  $('notice-diagnostics').textContent = rows.map(([label, value]) => label + '  ' + available(value)).join('\n');
}
function log(message) {
  const list = $('events');
  list.querySelector('.empty')?.remove();
  const item = document.createElement('li');
  item.textContent = message;
  list.prepend(item);
  while (list.children.length > 30) list.lastElementChild.remove();
}
function option(value,label) {
  const item = document.createElement('option');
  item.value = value; item.textContent = label;
  return item;
}
function defaultSelection(match) {
  return {pilot:match.kind === 'campaign' && match.crew === 'star_fox' ? 'fox_original' : 'wolf',
    vehicle:match.kind === 'campaign' && match.crew === 'star_fox' ? 'arwing' : 'wolfen', hue:0};
}
function matchLabel(match) {
  return match.kind === 'campaign' ? 'Main game / ' + crewName(match.crew) + ' crew' :
    STAGES.find(stage => stage.id === match.stage).name + ' / ' + match.rules[0].toUpperCase() + match.rules.slice(1);
}
function setPortrait(image,pilot,hue) {
  image.alt = pilot.name + ' radio portrait';
  const url = preparation.presentation?.portraits?.[pilot.id];
  image.hidden = !url;
  if (url) image.src = url;
  else image.removeAttribute('src');
  image.style.filter = 'hue-rotate(' + hueById(hue).degrees + 'deg)';
}

for (const pilot of PILOTS) {
  const label = document.createElement('label');
  label.className = 'pilot-card';
  label.htmlFor = 'pilot-' + pilot.id;
  const radio = document.createElement('input');
  radio.type = 'radio'; radio.name = 'pilot'; radio.id = label.htmlFor; radio.value = pilot.id;
  const art = document.createElement(pilot.portrait ? 'img' : 'span');
  if (pilot.portrait) {
    const url=preparation.presentation?.portraits?.[pilot.id];if(url)art.src=url; art.alt = pilot.name + ' radio portrait'; art.width = art.height = 44;
  } else {
    art.className = 'portrait-pending'; art.textContent = '?'; art.setAttribute('aria-hidden','true');
  }
  const name = document.createElement('strong'), detail = document.createElement('small');
  name.textContent = pilot.name;
  detail.textContent = pilot.unavailable || crewName(pilot.crew);
  label.append(radio,art,name,detail);
  $('pilot-cards').append(label);
  radio.addEventListener('change',() => {
    draftSelection.pilot = pilot.id;
    const match = session.setup?.match ?? DEFAULT_MATCH;
    if (match.kind === 'campaign' || pilot.signatureVehicle) draftSelection.vehicle = campaignVehicle(pilot);
    syncPresence(true);render();
  });
}
for (const vehicle of VEHICLES) $('vehicle').append(option(vehicle.id,vehicle.name));
for (const hue of HUES) {
  const label = document.createElement('label'), radio = document.createElement('input'), dot = document.createElement('span');
  label.className = 'hue-choice'; label.htmlFor = 'hue-' + hue.id;
  radio.type = 'radio'; radio.name = 'hue'; radio.id = label.htmlFor; radio.value = String(hue.id);
  dot.className = 'hue-dot'; dot.style.background = hue.color; dot.setAttribute('aria-hidden','true');
  label.append(radio,dot,document.createTextNode(hue.name));
  $('hue-options').append(label);
  radio.addEventListener('change',() => { draftSelection.hue = hue.id; syncPresence(true);render(); });
}
for (const stage of STAGES) $('map').append(option(stage.id,stage.name));

function syncPresence(force=false){
  if(!session?.setup)return;
  const transport=session.role==='host'?session:[...session.links.values()].find(link=>link.state==='connected')?.control;
  if(!transport)return;
  const member=session.setup.members.find(member=>member.peer===session.peer);
  const status=preparation.phase==='ready'?'signing-in':'hacking',hue=draftSelection?.hue??0;
  if(member?.selection&&!force&&status==='signing-in')return;
  const key=status+':'+hue;
  if(!force&&presenceKey===key&&presenceTransport===transport)return;
  presenceKey=key;presenceTransport=transport;
  if(!session.updatePilotStatus(status,hue)){presenceKey=null;presenceTransport=null;}
}
function renderSelection(state,active) {
  const setup = active ? state.setup : null;
  const ready = preparation.phase === 'ready';
  const guestDraft = state.role === 'guest' && (active || (state.phase === 'error' && state.room));
  const loadoutLocked = active && session.lockedLoadouts.has(session.peer);
  $('pilot-panel').hidden = !ready || !(setup || guestDraft);
  $('match-panel').hidden = !ready || !setup;
  if (!setup && !(ready && guestDraft)) return;
  const match = setup?.match ?? DEFAULT_MATCH;
  if (!draftSelection) draftSelection = defaultSelection(match);
  const campaign = match.kind === 'campaign';
  const pilot = pilotById(draftSelection.pilot);
  if (campaign && pilot.crew !== match.crew) draftSelection = defaultSelection(match);
  if (campaign) draftSelection.vehicle = campaignVehicle(pilotById(draftSelection.pilot));
  const selectedPilot = pilotById(draftSelection.pilot);
  syncPilotName(selectedPilot);
  for (const pilot of PILOTS) {
    const radio = $('pilot-' + pilot.id), label = radio.parentElement;
    const art=label.querySelector('img'),url=preparation.presentation?.portraits?.[pilot.id];
    if(art){art.hidden=!url;if(url&&art.getAttribute('src')!==url)art.src=url;if(!url)art.removeAttribute('src');}
    radio.checked = draftSelection.pilot === pilot.id;
    radio.disabled = loadoutLocked || selectionBusy || Boolean(pilot.unavailable) || (campaign && pilot.crew !== setup.match.crew);
    label.dataset.selected = String(radio.checked);
    label.dataset.unavailable = String(radio.disabled);
    label.querySelector('img')?.style.setProperty('filter',radio.checked ? 'hue-rotate(' + hueById(draftSelection.hue).degrees + 'deg)' : 'none');
  }
  for (const hue of HUES) {
    $('hue-' + hue.id).checked = draftSelection.hue === hue.id;
    $('hue-' + hue.id).disabled = selectionBusy || loadoutLocked;
  }
  for (const item of $('vehicle').options) {
    item.disabled = campaign && item.value !== draftSelection.vehicle;
  }
  $('vehicle').value = draftSelection.vehicle;
  shipPreview.select(draftSelection.vehicle,vehicleById(draftSelection.vehicle).name,hueById(draftSelection.hue).color);
  $('vehicle').disabled = selectionBusy || loadoutLocked;
  setPortrait($('pilot-preview'),selectedPilot,draftSelection.hue);
  $('pilot-preview-name').textContent = selectedPilot.name;
  $('pilot-preview-detail').textContent = crewName(selectedPilot.crew) + ' / ' + vehicleById(draftSelection.vehicle).name + ' / ' + hueById(draftSelection.hue).name;
  const waitingForHost = state.role === 'guest' && (!setup || state.phase !== 'connected');
  const accepted = setup?.members.find(member => member.peer === state.peer)?.selection;
  $('selection-status').textContent = waitingForHost ?
    (state.phase === 'error' ? 'Choose your pilot here. Rejoin the room to confirm.' : 'Choose your pilot while connecting. Confirmation opens when the host sends the room settings.') :
    selectionBusy ? 'Waiting for the host to confirm your pilot…' : accepted ?
    'Confirmed: ' + pilotById(accepted.pilot).name + ' / ' + vehicleById(accepted.vehicle).name + ' / ' + hueById(accepted.hue).name +
      (accepted.hue !== accepted.preferredHue ? '. The host assigned a distinct hue for this duplicate pilot.' : '.') :
    'Choose your pilot, starting aircraft, and hue, then confirm.';
  $('save-pilot').disabled = preparation.phase!=='ready' || loadoutLocked || selectionBusy || waitingForHost;
  $('crew-rule').textContent = !setup ? '' : campaign ? 'Main game uses one crew: ' + crewName(setup.match.crew) + ', with crew aircraft and signature ships.' :
    'Versus allows either crew and any available aircraft. Repeated pilots receive distinct hues.';
  if (!setup) return;
  if (!draftMatch) draftMatch = structuredClone(setup.match);
  const host = state.role === 'host';
  $('match-form').hidden = !host;
  $('match-summary').textContent = 'Host selection: ' + matchLabel(setup.match);
  $('mode').value = draftMatch.kind;
  $('vs-fields').hidden = draftMatch.kind !== 'versus';
  $('campaign-fields').hidden = draftMatch.kind !== 'campaign';
  if (draftMatch.kind === 'versus') {
    $('map').value = draftMatch.stage;
    const stage = STAGES.find(stage => stage.id === draftMatch.stage);
    $('rules').replaceChildren(...stage.rules.map(rule => option(rule,rule[0].toUpperCase()+rule.slice(1))));
    $('rules').value = draftMatch.rules;
  } else $('crew').value = draftMatch.crew;
  $('save-match').disabled = matchBusy || loadoutLocked;
  syncPresence();
}
let unmountPreparation, guestPreparationRoom;
let relayRetryUsed = false, retryingRelay = false, fallbackRoom;
function render() {
  if(disposed)return;
  const state = session.state;
  for (const peer of lastInputs.keys()) if (!state.peers.some(member => member.peer === peer)) lastInputs.delete(peer);
  const connections = state.connections || [];
  const live = connections.filter(connection => connection.state === 'connected').length;
  const active = !['idle','closed','error'].includes(state.phase);
  const inRoom = active && Boolean(state.room);
  const hosting = inRoom && state.role === 'host';
  const host = state.peers.find(peer => peer.role === 'host');
  $('setup').hidden = inRoom;
  $('room').hidden = !inRoom && !state.failures.length;
  $('room').querySelector('.room-heading').hidden = !inRoom;
  $('room').dataset.role = state.role || '';
  const preparingOwnGame = Boolean(guestPreparationRoom);
  const needsFiles = preparation.phase !== 'ready';
  const mountLocalPreparation = hosting || preparingOwnGame;
  $('prepare-own-game').hidden = !needsFiles || preparingOwnGame || retryingRelay || state.phase !== 'error' || !fallbackRoom;
  $('preparation-panel').hidden = !needsFiles || !mountLocalPreparation;
  $('preparation-title').textContent = hosting ? 'Prepare the host game' : 'Prepare your own copy';
  $('guest-preparation-note').hidden = !preparingOwnGame;
  $('cancel-own-game').hidden = !preparingOwnGame;
  $('cancel-own-game').disabled = preparation.phase === 'preparing';
  if (mountLocalPreparation && !unmountPreparation) {
    unmountPreparation = mountPreparation($('local-preparation'), {singlePicker:true, hideControlsAfterExtraction:true});
  } else if (!mountLocalPreparation && unmountPreparation) {
    unmountPreparation();
    unmountPreparation = undefined;
    $('local-preparation').replaceChildren();
  }
  if (state.role === 'host' && preparation.phase !== 'ready')
    session.reportActivity(preparation.phase === 'preparing' ? 'hacking' :
      preparation.phase === 'error' ? 'preparation-failed' : 'logging-in', preparation.percent ?? null);
  const waitingForGame = host?.prepared ? 'Connecting to receive the host’s game…' :
    host?.activity === 'preparation-failed' ? 'The host could not prepare the game. Waiting for the host to retry.' :
    host?.activity === 'hacking' && host.percent === 100 ? 'The host is finishing the game files…' :
    'Waiting for the host to prepare the game…';
  const confirmed = state.setup?.members.some(member => member.peer === state.peer && member.selection);
  $('game-panel').hidden = !active || !confirmed;
  $('room-code').textContent = inRoom ? state.room : '';
  if (inRoom) $('code').value = '';
  $('status').textContent = state.phase === 'idle' ? 'Create a room, or enter a friend’s code.' :
    state.phase === 'closed' ? 'Room connection ended. You can create or join another room.' :
    state.phase === 'error' ? (state.error || 'The connection stopped. Try another room.') :
    !state.room ? 'Connecting to the room…' :
    state.role === 'host' && preparation.phase === 'preparing' ? 'Preparing the game for your guests…' :
    state.role === 'host' && preparation.phase !== 'ready' ? 'Share the code and choose your game file below.' :
    state.role === 'guest' && preparation.phase !== 'ready' ?
      (transferMessage || waitingForGame) :
    state.role === 'host' ? 'Hosting / ' + live + ' guest connection' + (live === 1 ? '' : 's') + ' open' :
    live ? 'Connected to host' : 'Connecting to host…';
  $('host').disabled = active || preparingOwnGame || retryingRelay; $('join').disabled = active || preparingOwnGame || retryingRelay; $('leave').disabled = !active;
  $('send-input').disabled = window.STARWOLF_GAME?.running || !active || state.role !== 'guest' || live === 0;
  $('send-state').disabled = window.STARWOLF_GAME?.running || !active || state.role !== 'host' || live === 0;
  const failed = new Map(state.failures.map(peer => [peer.peer, peer]));
  const roster = inRoom ? state.peers.map(peer => failed.get(peer.peer) || peer) : [];
  for (const [id, peer] of failed) {
    if (!roster.some(member => member.peer === id)) roster.push(peer);
  }
  const present=new Set(roster.map(peer=>peer.peer));
  for(const [peer,view]of rosterViews)if(!present.has(peer)){clearTimeout(view.loginTimer);view.preview?.destroy();view.rain?.destroy();view.item.remove();rosterViews.delete(peer);}
  for(const peer of roster){
    let view=rosterViews.get(peer.peer);
    if(!view){
      const item=document.createElement('li'),identity=document.createElement('div'),image=document.createElement('img'),text=document.createElement('div'),name=document.createElement('strong'),detail=document.createElement('small'),status=document.createElement('span'),canvas=document.createElement('canvas'),caption=document.createElement('figcaption'),rainCanvas=document.createElement('canvas');
      item.className='squadron-card';item.dataset.peer=peer.peer;item.dataset.role=peer.role;identity.className='roster-identity';image.className='roster-portrait';image.width=image.height=44;detail.className='roster-detail';
      rainCanvas.className='radio-rain';rainCanvas.setAttribute('role','img');rainCanvas.setAttribute('aria-label','Anonymous radio transmission');canvas.className='roster-ship';
      const progress = document.createElement('progress');
      progress.className = 'roster-progress'; progress.max = 100; progress.hidden = true;
      text.append(name,detail);identity.append(rainCanvas,image,text,progress);item.append(identity,canvas,caption,status);$('peers').append(item);
      view={item,image,name,detail,status,canvas,caption,progress,rainCanvas,rain:new RadioRain(rainCanvas),preview:null};
      if (state.role === 'host' && peer.role === 'guest') {
        const button = view.removeGuest = document.createElement('button');
        button.type = 'button';
        button.className = 'remove-guest';
        button.textContent = '×';
        button.addEventListener('click', async () => {
          const current = session;
          button.disabled = true;
          try { await current.kickGuest(peer.peer); }
          catch (error) {
            if (current === session) notice(error.message);
            button.disabled = false;
          }
        });
        item.append(button);
      }
      if (peer.role === 'guest') {
        view.loggingIn = true;
        view.loginTimer = setTimeout(() => {
          view.loggingIn = false;
          render();
        }, 1000);
      }
      rosterViews.set(peer.peer,view);
    }
    view.name.textContent=peer.name+(peer.peer===state.peer?' / you':'');
    if (view.removeGuest) {
      view.removeGuest.hidden = !state.peers.some(member => member.peer === peer.peer);
      view.removeGuest.setAttribute('aria-label', 'Remove ' + peer.name + ' from room');
    }
    const member=state.setup?.members.find(member=>member.peer===peer.peer);
    const uplink = peer.role === 'host' && !peer.failure
      ? (peer.peer === state.peer ? state.uplink : peer.uplink) : null;
    const uploading = Number.isFinite(uplink);
    const selected = !peer.failure && !uploading && member?.selection;
    const hue=hueById(selected?.hue??member?.hue??0);
    const hasPortrait=preparation.phase==='ready' && Boolean(selected&&preparation.presentation?.portraits?.[selected.pilot]);
    const hasShip=preparation.phase==='ready' && Boolean(selected&&preparation.presentation?.meshes?.[selected.vehicle]);
    view.rainCanvas.hidden=hasPortrait;
    let activity = peer.peer === state.peer
      ? (preparation.phase === 'ready' ? 'ready' : session.activity.activity)
      : peer.activity;
    if (peer.failure) activity = 'failed';
    else if (uploading) activity = 'uploading';
    else if (peer.role === 'guest' && activity === 'logging-in' && !view.loggingIn) activity = 'waiting-for-host';
    const activityLabel = peer.failure || (uploading
      ? 'Uplink ' + (uplink >= 1e6 ? (uplink / 1e6).toFixed(1) + ' MB/s' : Math.round(uplink / 1000) + ' kB/s')
      : activity === 'ready' ? 'Choosing a pilot' : activity === 'hacking' ? 'Hacking' :
      activity === 'synchronizing' ? 'Synchronizing' : activity === 'waiting-for-host' ? waitingForGame :
        activity === 'preparation-failed' ? 'Game preparation failed' : 'Logging in');
    const percent = peer.peer === state.peer ? session.activity.percent : peer.percent;
    view.item.dataset.activity = selected ? 'confirmed' : activity;
    if (peer.failure) view.detail.setAttribute('role','alert');
    else view.detail.removeAttribute('role');
    view.progress.hidden = Boolean(selected) || (activity !== 'hacking' && activity !== 'synchronizing');
    if (!view.progress.hidden) {
      view.progress.setAttribute('aria-label', peer.name + (activity === 'hacking' ? ' extraction progress' : ' transfer progress'));
      if (Number.isInteger(percent)) view.progress.value = percent;
      else view.progress.removeAttribute('value');
    }
    view.rain.setMode(activity);
    view.rainCanvas.setAttribute('aria-label', activity === 'ready' ? 'Unknown pilot' : activityLabel);
    view.canvas.hidden=!hasShip;view.caption.hidden=!hasShip;
    if(selected){
      if(hasPortrait)setPortrait(view.image,pilotById(selected.pilot),selected.hue);
      else{view.image.hidden=true;view.image.removeAttribute('src');}
      view.detail.textContent=pilotById(selected.pilot).name+' / '+vehicleById(selected.vehicle).name+' / '+hue.name;
      view.item.style.setProperty('--pilot-hue',hue.color);
      if(hasShip){view.preview??=new ShipPreview(view.canvas,view.caption);view.preview.select(selected.vehicle,vehicleById(selected.vehicle).name,hue.color);}
    }else{
      view.image.hidden=true;view.image.removeAttribute('src');
      view.detail.textContent = (activity === 'hacking' || activity === 'synchronizing') && Number.isInteger(percent)
        ? activityLabel + ' ' + percent + '%' : activityLabel;
      view.item.style.setProperty('--pilot-hue',hue.color);
    }
    if(!hasShip){view.preview?.destroy();view.preview=null;}
    const connection=connections.find(item=>item.peer===peer.peer);
    view.status.textContent=peer.failure?'Disconnected':peer.role==='host'?'Host':connection?.state||'Guest';

  }
  const availability=window.STARWOLF_GAME?.launchAvailability(state.setup);
  $('launch-availability').textContent=availability?.reason||'';
  const game = window.STARWOLF_GAME;
  const waitingForHost = state.role === 'guest' && !game?.invitation;
  $('launch-game').textContent = launching ? 'Loading game…' : state.role === 'guest' ? 'Join game' : 'Start game';
  $('launch-game').disabled = launching || !availability?.available || waitingForHost || preparation.phase !== 'ready' || game.running || game.closed;
  if (confirmed && waitingForHost) $('launch-availability').textContent = 'Your pilot is ready. Waiting for the host to start.';
  $('choose-campaign').setAttribute('aria-pressed',String(draftMatch?.kind==='campaign'));
  $('choose-versus').setAttribute('aria-pressed',String(draftMatch?.kind!=='campaign'));
  renderSelection(state,active);
}
function resetGame(created) {
  window.STARWOLF_GAME?.close();
  $('launch-game').disabled=true;
  $('game-status').textContent='';
  $('game-container').replaceChildren();
  const game=window.STARWOLF_GAME=new NetworkGame(created,$('game-container'));
  game.addEventListener('status',event=>{if(session!==created)return;render();$('game-status').textContent=event.detail.message;});
  game.addEventListener('error',event=>{if(session===created)notice(event.detail.message);});
}
function resetRosterViews() {
  for(const view of rosterViews.values()){clearTimeout(view.loginTimer);view.preview?.destroy();view.rain?.destroy();view.item.remove();}rosterViews.clear();
}
function newSession(previousDraft = null) {
  requestedName = null;presenceKey=presenceTransport=null;
  transferMessage = '';launching = false;
  resetRosterViews();
  inputSequence = snapshotTick = 0; lastInputs.clear();
  draftSelection = previousDraft; draftMatch = null; selectionBusy = matchBusy = false;
  const created = session = new BrowserSession({preparation});
  resetGame(created);
  created.addEventListener('host-changed', ({detail}) => {
    if (session !== created) return;
    draftMatch = null;
    inputSequence = snapshotTick = 0;
    lastInputs.clear();
    selectionBusy = matchBusy = launching = false;
    presenceKey = presenceTransport = null;
    transferMessage = '';
    resetRosterViews();
    resetGame(created);
    notice(created.role === 'host' ? 'The previous host left. You are now the host.' :
      detail.host.name + ' is now hosting this room.');
  });
  window.STARWOLF_MP = created;
  created.addEventListener('transfer', event => {
    if (session !== created) return;
    transferMessage = event.detail.message;
    render();
  });
  created.addEventListener('statechange',() => {
    if (session !== created) return;
    if (created.phase === 'error' && created.role === 'guest' && created.room) $('code').value = created.room;
    if (created.gameTransferFailed && created.room) fallbackRoom = created.room;
    if (created.phase === 'connected') fallbackRoom = undefined;
    if (retryingRelay && ['connected','error','closed'].includes(created.phase)) {
      retryingRelay = false;
      if (created.phase === 'connected') notice('');
    }
    if (!relayRetryUsed && created.phase === 'error' && created.retryableRelayFailure && created.room) {
      relayRetryUsed = retryingRelay = true;
      notice('The guest connection failed while finding a relay. Retrying once…');
      queueMicrotask(() => {
        if (disposed || session !== created) return;
        $('code').value = created.room;
        void connect('guest', true);
      });
    }
    render();
  });
  created.addEventListener('error',event => {
    if (session !== created) return;
    const message = event.detail?.message || 'Connection failed.';
    record(proof.errors,message); notice(message,event.detail?.diagnostics); render();
  });
  created.addEventListener('input',event => {
    if (session !== created) return;
    record(proof.inputs,event.detail); lastInputs.set(event.detail.peer,event.detail.message.seq);
    log('Received input #' + event.detail.message.seq + ' from player ' + (event.detail.slot+1) + ' over WebRTC.');
  });
  created.addEventListener('snapshot',event => {
    if (session !== created) return;
    record(proof.snapshots,event.detail);
    log('Received snapshot #' + event.detail.tick + ' with ' + event.detail.players.length + ' player states over WebRTC.');
  });
  render();
}
async function connect(role, automaticRetry = false) {
  if (!automaticRetry) {
    relayRetryUsed = retryingRelay = false;
    fallbackRoom = undefined;
    notice('');
  }
  try {
    const code = $('code').value.trim().toUpperCase();
    if (session.phase !== 'idle') {
      const previousDraft = role === 'guest' && session.role === 'guest' && session.room === code ? draftSelection : null;
      await session.close();
      newSession(previousDraft);
    }
    if (role === 'host') {
      await session.host($('name').value.trim() || pilotById(draftSelection?.pilot || 'wolf').name);
      void preparation.warmup();
    }
    else await session.join(code,$('name').value.trim() || pilotById(draftSelection?.pilot || 'wolf').name);
  } catch(error) { notice(error.message); }
}
$('prepare-own-game').addEventListener('click', () => {
  if (!fallbackRoom || session.phase !== 'error' || retryingRelay || guestPreparationRoom || preparation.phase === 'ready') return;
  guestPreparationRoom = fallbackRoom;
  render();
  $('local-preparation').querySelector('[data-byorom-rom]')?.focus();
});

function finishGuestPreparation() {
  if (!guestPreparationRoom || disposed) return;
  $('code').value = guestPreparationRoom;
  guestPreparationRoom = undefined;
  void connect('guest');
}

$('cancel-own-game').addEventListener('click', finishGuestPreparation);
$('host').addEventListener('click',() => connect('host'));
$('join').addEventListener('click',() => connect('guest'));
$('code').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !$('join').disabled) void connect('guest');
});
$('leave').addEventListener('click',async () => { try { await session.close(); } catch(error) { notice(error.message); } render(); });
$('vehicle').addEventListener('change',() => { draftSelection.vehicle = $('vehicle').value; syncPresence(true);render(); });
$('loadout-form').addEventListener('submit',async event => {
  event.preventDefault();
  if ($('save-pilot').disabled) return;
  notice(''); selectionBusy = true; render();
  const current = session;
  try { syncPresence();const accepted=await current.selectLoadout({...draftSelection});if(session===current)syncPilotName(pilotById(accepted.pilot),true); }
  catch(error) { if (session === current) notice(error.message); }
  finally { if (session === current) { selectionBusy = false; render(); } }
});
$('mode').addEventListener('change',() => {
  draftMatch = $('mode').value === 'campaign' ? {kind:'campaign',crew:pilotById(draftSelection.pilot).crew} : {...DEFAULT_MATCH};
  render();
});
$('map').addEventListener('change',() => {
  const stage = STAGES.find(stage => stage.id === $('map').value);
  draftMatch.stage = stage.id;
  if (!stage.rules.includes(draftMatch.rules)) draftMatch.rules = stage.rules[0];
  render();
});
$('rules').addEventListener('change',() => { draftMatch.rules = $('rules').value; });
$('crew').addEventListener('change',() => { draftMatch.crew = $('crew').value; });
$('match-form').addEventListener('submit',async event => {
  event.preventDefault(); notice(''); matchBusy = true; render();
  try { await session.configureMatch({...draftMatch}); }
  catch(error) { notice(error.message); }
  finally { matchBusy = false; render(); }
});
$('relay-test-link').addEventListener('click', () => { $('proof').open = true; });
$('test-relays').addEventListener('click', async () => {
  const button = $('test-relays'), status = $('relay-test-status'), results = $('relay-test-results');
  button.disabled = true;
  status.hidden = false;
  status.textContent = 'Testing the signaling service and TURN relay ports…';
  results.hidden = true;
  results.replaceChildren();
  try {
    const response = await fetch('/api/config', {cache:'no-store', signal:AbortSignal.timeout(10000)});
    if (!response.ok) throw Error('HTTP ' + response.status);
    const {iceServers} = await response.json();
    status.textContent = 'Signaling reached. Checking whether the browser can obtain a relay address…';
    const endpoints = await testRelays(iceServers);
    const descriptions = {
      allocated: 'Relay address obtained',
      'no-address': 'Finished checking without a relay address',
      'timed-out': 'Timed out waiting for a relay address',
      'browser-error': 'The browser could not start the relay check'
    };
    for (const {port, transport, state, elapsedMs, codes} of endpoints) {
      const item = document.createElement('li');
      item.textContent = `Port ${port} (${transport}) · ${descriptions[state]} · ${(elapsedMs / 1000).toFixed(1)} s` +
        (codes.length ? ' · ICE codes ' + codes.join(', ') : '');
      results.append(item);
    }
    results.hidden = !endpoints.length;
    status.textContent = endpoints.length
      ? 'Signaling reached. The relay check runs on this device without a host or a game download.'
      : 'Signaling reached. This server did not supply any TURN relay ports.';
  } catch (error) {
    status.textContent = 'Could not load the relay configuration from signaling. ' + error.message;
  } finally {
    button.disabled = false;
  }
});
$('send-input').addEventListener('click',() => {
  try { session.sendInput({seq:++inputSequence,stickX:.5,stickY:-.25,buttons:1,spawn:1}); log('Sent control sample #' + inputSequence + '.'); }
  catch(error) { notice(error.message); }
});
$('send-state').addEventListener('click',() => {
  try {
    const peers = session.state.peers;
    session.publishSnapshot({tick:++snapshotTick,players:peers.map(peer => ({slot:peer.slot,x:peer.slot*100,y:50,z:0,spawn:1})),
      acks:peers.map(peer => ({slot:peer.slot,seq:lastInputs.get(peer.peer)||0}))});
    log('Sent world snapshot #' + snapshotTick + '.');
  } catch(error) { notice(error.message); }
});
newSession();
const preparationChanged=()=>{syncPresence();render();};
const reportPrepared = () => {
  if (guestPreparationRoom) { finishGuestPreparation(); return; }
  const current = session;
  current.reportPrepared().catch(error => { if (current === session && !current.abort.signal.aborted) notice(error.message); });
};
preparation.addEventListener('ready',reportPrepared);
preparation.addEventListener('statechange',preparationChanged);
void preparation.init();
function dispose(){
  if(disposed)return;
  disposed=true;
  preparation.removeEventListener('ready',reportPrepared);
  preparation.removeEventListener('statechange',preparationChanged);
  unmountPreparation?.();
  shipPreview.destroy();
  for(const view of rosterViews.values()){clearTimeout(view.loginTimer);view.preview?.destroy();view.rain.destroy();}
  rosterViews.clear();
}
window.STARWOLF_DISPOSE=dispose;
window.addEventListener('pagehide',event=>{if(!event.persisted)dispose();});
for(const link of document.querySelectorAll('a[href="/"]'))link.addEventListener('click',async event=>{if(window.parent===window)return;event.preventDefault();await session.close();window.parent.postMessage({type:'starwolf-back-to-setup'},location.origin);});

$('launch-game').addEventListener('click', async () => {
  if (launching) return;
  const game = window.STARWOLF_GAME;
  launching = true;
  render();
  try {
    await game.prepare();
    if (game === window.STARWOLF_GAME && !game.closed) await game.launch();
  } catch (error) {
    if (game === window.STARWOLF_GAME) notice(error.message);
  } finally {
    if (game === window.STARWOLF_GAME) { launching = false; render(); }
  }
});

for(const [id,kind]of [['choose-versus','versus'],['choose-campaign','campaign']])$(id).addEventListener('click',()=>{$('mode').value=kind;$('mode').dispatchEvent(new Event('change',{bubbles:true}));});
window.addEventListener('message',event=>{
  if(event.origin===location.origin && event.source===window.STARWOLF_GAME?.engine?.frame?.contentWindow && event.data?.type==='starwolf-open-multiplayer'){document.querySelector('#pilot-cards input:checked')?.focus({preventScroll:true});}
});
