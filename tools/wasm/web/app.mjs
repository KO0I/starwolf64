import {preparation} from './shared/preparation.mjs';
import {fetchVerified,sha256,validateArchives} from './files.mjs';
import {zipStored} from './zip.mjs';
import {renderSoundEffects} from './sfx-playlist.mjs';
import {prepareRom} from './rom-patch.mjs';
import {pilots,crewRoles,campaignFor,availablePilots,defaultSelection,validateSelection,restoreSiteSelection,usesLegacyCartridgeRoster,nativeSettings,selectionHues,applyDownloadPreset} from './campaigns.mjs';
import {offlineSnapshot,removeOffline,restoreOffline,saveOffline,serviceWorkerPath} from './offline.mjs';
const $=id=>document.getElementById(id);
const base=new URL('./',location.href);
let manifest,archives,frame,multiplayer,preparedMode=false;
let sourceRom,preparedRom,preparedCampaign,selection=defaultSelection('original'),downloadFormat='rom',loading=false,exporting=false,playerGeneration=0;
try {
  const saved=JSON.parse(localStorage.getItem('starwolf-campaign-setup'));
  selection=restoreSiteSelection(saved);
  if(saved.rosterVersion===undefined)saveSelection();
} catch {}
const renderResolution=$('render-resolution');
try {
  const saved=localStorage.getItem('starwolf-render-resolution');
  if ([...renderResolution.options].some(option=>option.value===saved)) renderResolution.value=saved;
} catch {}
renderResolution.addEventListener('change',()=>{
  try {localStorage.setItem('starwolf-render-resolution',renderResolution.value);} catch {}
});
const patches=new Map();
let savedOffline=null, offlineWorking=false;
const workers=location.protocol!=='file:' && navigator.serviceWorker;
const workerUrl=new URL(serviceWorkerPath,base).href;
const offlineSupported=!!workers && 'caches' in window;
const workerControlsPage=()=>workers?.controller?.scriptURL===workerUrl;

function offlineMessage(message) {
  $('offline-status').textContent=message;
  $('offline-status').hidden=!message;
}
if (offlineSupported) {
  workers.addEventListener('controllerchange',()=>{
    if (!workerControlsPage()) return;
    if (!crossOriginIsolated) location.reload();
    else syncActions();
  });
  workers.register(workerUrl,{type:'module'}).catch(()=>{
    if (!workerControlsPage() && !preparedMode) offlineMessage('Offline storage is unavailable in this browser session.');
  });
}
function saveSelection() {
  try {localStorage.setItem('starwolf-campaign-setup',JSON.stringify({...selection,rosterVersion:2}));} catch {}
}
function syncPlayedRoster() {
  const roster=frame?.contentWindow?.STARSHIP_ROSTER;
  if(exporting||!roster?.ready||!Array.isArray(roster.pilots)||roster.pilots.length!==4)return;
  const keys=roster.pilots.map(id=>pilots.find(pilot=>pilot.native===id)?.key);
  if(keys.some(key=>!key)||keys.every((key,slot)=>key===selection.pilots[slot]))return;
  selection={...selection,pilots:keys};
  saveSelection();
  renderSelection();
}
function legacyCartridgePilot(pilot) {
  return Number.isInteger(pilot?.rom)&&pilot.rom<4;
}
function canDownloadRom() {
  const choice=manifest?.romDownloads?.[selection.campaign];
  if(!choice||!(sourceRom||preparedCampaign===selection.campaign&&preparedRom))return false;
  if(choice.rosterSlots)return selection.pilots.every((key,slot)=>choice.rosterSlots[slot]?.every(row=>row.sources[key]));
  if(choice.pilotPreset)return selection.pilots.every(key=>legacyCartridgePilot(pilots.find(p=>p.key===key)));
  return selection.campaign!=='original'||usesLegacyCartridgeRoster(selection);
}
function syncActions() {
  const busy=loading||exporting||sfxWorking||offlineWorking;
  const ready=!!archives&&!!frame&&!busy;
  const downloadReady=ready&&(downloadFormat==='pc'||canDownloadRom());
  const label=exporting?'Building download…':downloadFormat==='rom'?'ROM (.z64)':'Browser Edition Download (.zip)';
  $('play').disabled=!ready;
  for(const button of [$('download'),$('game-download')]){button.disabled=!downloadReady;button.textContent=label;}
  $('download-format').disabled=busy;
  $('download-mod').disabled=!archives||busy;
  $('sound-effects').disabled=!archives||busy;
  $('rom').disabled=busy||preparedMode||!manifest;
  $('players').disabled=$('lead-input').disabled=busy;
  $('campaign').disabled=busy||preparedMode;
  $('save-offline').hidden=!offlineSupported||preparedMode;
  $('save-offline').disabled=busy||!workerControlsPage()||(!savedOffline&&!sourceRom);
  $('save-offline').textContent=savedOffline?'Remove offline copy':'Save for offline';
  document.querySelectorAll('#pilots select').forEach(input=>{input.disabled=busy;});
  $('download-format-note').textContent=downloadFormat==='pc'?'Runs locally in your browser with the included Python 3 launcher.':
    selection.campaign==='custom'&&!manifest?.romDownloads?.custom?'The custom forward campaign currently uses the browser engine. Choose Browser Edition Download to export it.':
    selection.campaign==='original'&&!manifest?.romDownloads?.original?.rosterSlots&&manifest?.romDownloads?.original?.pilotPreset&&selection.pilots.some(key=>!legacyCartridgePilot(pilots.find(p=>p.key===key)))?'The Original ROM supports Wolf, Krystal, Kami and Panther. Choose Browser Edition Download for the full roster.':
    selection.campaign==='original'&&!manifest?.romDownloads?.original?.rosterSlots&&!manifest?.romDownloads?.original?.pilotPreset&&!usesLegacyCartridgeRoster(selection)?'This older cartridge has a fixed crew. Choose Browser Edition Download for your selected lineup.':
    !manifest?.romDownloads?.[selection.campaign]?'This site build does not include this ROM download.':
    !(sourceRom||preparedCampaign===selection.campaign&&preparedRom)?(preparedMode?'This browser copy has no cartridge ROM. Return to the browser builder and prepare your base ROM to create one.':'Choose a supported ROM to prepare this download.'):
    selection.campaign==='reverse'&&!canDownloadRom()?'This lineup is available in Starship. For a Reverse ROM, choose from '+manifest.romDownloads.reverse.pilotPreset.pilots.map(pilot=>pilot.name).join(', ')+'.':
    selection.campaign==='reverse'?'Includes your selected co-op pilots. Requires an Expansion Pak or 8 MiB emulator setting.':
    manifest.romDownloads[selection.campaign].rosterSlots?'Main Game uses your selected crew. Use an Expansion Pak or set your emulator to 8 MiB for the selected models.':
    manifest.romDownloads[selection.campaign].localCoop?'Includes Main Game and Versus → Co-op Campaign for 2–4 players. Co-op requires 8 MiB.':
    'Original missions with the built-in custom crew.';
}
function renderSelection() {
  $('campaign').value=selection.campaign;
  $('players').value=String(selection.players??1);
  $('coop-options').hidden=!(selection.players>1);
  $('lead-input').value=selection.keyboardLead?'keys':'pad';
  $('campaign-description').textContent=campaignFor(selection.campaign).description;
  const choice=manifest?.romDownloads?.[selection.campaign];
  const cartridge=downloadFormat==='rom';
  const crew=selection.pilots.map(key=>pilots.find(p=>p.key===key));
  const legacyPreset=choice?.pilotPreset&&!choice?.rosterSlots&&crew.every(legacyCartridgePilot);
  const reverseColors=selection.campaign==='reverse'&&choice?.rosterSlots&&crew.every(pilot=>Number.isInteger(pilot.rom));
  const romColors=cartridge&&(legacyPreset||reverseColors);
  const hues=selectionHues(selection,romColors?'emulator':'native');
  $('pilots').replaceChildren(...selection.pilots.map((key,slot)=>{
    const label=document.createElement('label');label.textContent=`Pilot ${slot+1} · ${crewRoles[slot]}'s role`;
    const input=document.createElement('select');input.id='pilot-'+slot;input.dataset.slot=slot;
    for(const pilot of availablePilots(selection.campaign)){const option=document.createElement('option');option.value=pilot.key;option.textContent=pilot.name;input.append(option);}
    input.value=key;input.addEventListener('change',changeSelection);
    const note=document.createElement('small'),chip=document.createElement('span');chip.className='pilot-color';
    const pilot=pilots.find(p=>p.key===key);
    chip.style.background=romColors?pilots.find(p=>p.rom===hues[slot]).color:pilot.color;
    if(!romColors)chip.style.filter=`hue-rotate(${hues[slot]}deg)`;
    const duplicate=selection.pilots.slice(0,slot).includes(key);
    note.append(chip,duplicate?'Distinct duplicate hue':'Character color');label.append(input,note);return label;
  }));
  $('pilot-note').textContent=
    'Pilot 1 is your character. The other three slots choose your single-player crew. Duplicate pilots receive distinct hues.'+(romColors?' Color swatches show the ROM palette; duplicate colors differ in the browser edition.':'');
  syncActions();
}
async function changeSelection(event) {
  if(event.target.id==='campaign') {
    selection=defaultSelection(event.target.value);
  } else if(['players','lead-input'].includes(event.target.id)) {
    selection=validateSelection({...selection,players:Number($('players').value),keyboardLead:$('lead-input').value==='keys'});
  } else selection.pilots[Number(event.target.dataset.slot)]=event.target.value;
  saveSelection();renderSelection();
  if(archives) {try{await readyPlayer();}catch(error){fail(error);}}
}
for(const id of ['campaign','players','lead-input'])$(id).addEventListener('change',changeSelection);
$('download-format').value=downloadFormat;
$('download-format').addEventListener('change',event=>{downloadFormat=event.target.value;renderSelection();});
async function selectedRom() {
  const choice=manifest.romDownloads?.[selection.campaign];
  if(!choice)throw Error('This campaign does not have a ROM download.');
  let bytes;
  if(preparedRom&&preparedCampaign===selection.campaign)bytes=preparedRom;
  else {
    if(!sourceRom)throw Error('Prepare your base ROM to create this download.');
    if(!patches.has(choice.patch))patches.set(choice.patch,JSON.parse(new TextDecoder().decode(await fetchVerified(base,choice.patch,manifest.files[choice.patch]))));
    bytes=await prepareRom(sourceRom,patches.get(choice.patch));
  }
  return choice.pilotPreset||choice.rosterSlots?applyDownloadPreset(bytes,choice,selection):bytes;
}
window.STARWOLF_PREPARATION={phase:'loading'};
function status(phase,message) {
  window.STARWOLF_PREPARATION={phase,message,assetSetSha256:manifest?.modAssetSetSha256};
  $('status').textContent=message;
}
function fail(error) {
  resetSoundEffects();archives=null;loading=false;++playerGeneration;
  $('error').textContent=error.message||String(error);$('error').hidden=false;
  const canRetry=manifest?.format==='starwolf64-wasm-site-v1'&&!preparedMode;
  $('rom').disabled=!canRetry;status('error',canRetry?'Preparation stopped. Choose a ROM to try again.':'Reload this page or download a fresh copy to try again.');
  syncActions();
}
async function extractRom(file) {
  const bar=$('asset-progress'), percent=$('asset-percent'), elapsed=$('extraction-elapsed');
  bar.hidden=percent.hidden=true;
  $('extraction-progress').hidden=false;
  const started=performance.now();
  function updateElapsed() {
    const seconds=Math.floor((performance.now()-started)/1000);
    elapsed.textContent=`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')} elapsed`;
  }
  updateElapsed();
  const timer=setInterval(updateElapsed,1000);
  let worker;
  try {
    worker=new Worker(new URL('./prepare-worker.mjs',base),{type:'module'});
    return await new Promise((done,reject)=>{
      worker.onerror=event=>reject(Error(event.message||'The asset worker stopped unexpectedly.'));
      worker.onmessage=({data})=>{
        if(data.type==='progress') {
          if($('status').textContent!==data.message) status('preparing',data.message);
          preparation.state('preparing',data.message,'',data.percent);
          if(Number.isInteger(data.percent)) {
            bar.value=data.percent;
            percent.textContent=data.percent===100?'100% of base assets extracted':`About ${data.percent}% of base assets extracted`;
            bar.hidden=percent.hidden=false;
          }
        } else if(data.type==='error') reject(Error(data.message));
        else if(data.type==='complete') done(data);
      };
      worker.postMessage({file,manifest,base:base.href});
    });
  } finally {
    clearInterval(timer);
    updateElapsed();
    worker?.terminate();
  }
}
async function prepare(file) {
  resetSoundEffects();
  loading=true;sourceRom=preparedRom=null;preparedCampaign=null;syncActions();
  $('rom').disabled=true;$('play').disabled=true;$('download').disabled=true;$('error').hidden=true;
  frame?.remove();frame=null;archives=null;
  status('preparing','Checking your ROM');
  try {
    const prepared=await extractRom(file);
    archives=prepared.archives;sourceRom=prepared.rom;
    validateArchives(archives);
    await readyPlayer();
  } catch(error) {fail(error);}
}
async function readyPlayer() {
  const generation=++playerGeneration;
  validateArchives(archives);
  loading=true;syncActions();
  await preparation.init();
  if(generation!==playerGeneration)return;
  await preparation.accept(archives);
  if(generation!==playerGeneration)return;
  frame?.remove();frame=null;
  status('starting-player','Loading the player');
  if(generation!==playerGeneration)return;
  frame=document.createElement('iframe');frame.id='game';frame.title='Starwolf game';
  frame.allow='autoplay; fullscreen; gamepad';frame.allowFullscreen=true;
  frame.src=new URL('runtime/Starship.html?prepared=1',base).href;
  $('game-host').append(frame);
  const deadline=Date.now()+90000;
  while(!frame.contentWindow?.STARSHIP_RUNTIME_READY) {
    if(generation!==playerGeneration)return;
    if(Date.now()>deadline) throw Error('The player did not initialize. Reload and try again.');
    await new Promise(done=>setTimeout(done,100));
  }
  frame.contentWindow.addEventListener('starship-game-state',syncPlayedRoster);
  frame.contentWindow.STARSHIP_INSTALL_SELECTION(nativeSettings(selection));
  frame.contentWindow.STARSHIP_INSTALL_ASSETS(archives);
  status('ready','Starwolf is ready.');
  loading=false;syncActions();
}
$('rom').addEventListener('change',()=>{const file=$('rom').files[0];if(file) prepare(file);});
$('play').addEventListener('click',()=>{
  if(!frame||!archives) return;
  $('setup').hidden=true;$('toolbar').hidden=false;$('game-host').hidden=false;
  document.body.classList.add('playing');
  frame.focus({preventScroll:true});
  const runtime=frame.contentWindow;
  if (runtime.STARSHIP_SET_GRAPHICS_QUALITY) runtime.STARSHIP_SET_GRAPHICS_QUALITY(renderResolution.value);
  else runtime.STARSHIP_SET_RENDER_RESOLUTION?.(renderResolution.value==='reduced');
  frame.contentWindow.document.getElementById('launch').click();
  status('playing','Game running');
});
$('change-rom').addEventListener('click',()=>location.reload());
function openMultiplayer() {
  if (!multiplayer) {
    ++playerGeneration;
    frame?.remove(); frame=null;
    multiplayer=document.createElement('iframe'); multiplayer.id='multiplayer-frame'; multiplayer.title='Sargasso Lounge';
    multiplayer.allow='autoplay; fullscreen; gamepad'; multiplayer.allowFullscreen=true;
    multiplayer.src=new URL('multiplayer/',base).href; $('game-host').append(multiplayer);
  }
  $('setup').hidden=true; $('toolbar').hidden=false; $('game-host').hidden=false;
  multiplayer.hidden=false; document.body.classList.add('playing');
}
document.querySelector('[data-multiplayer-link]').addEventListener('click',event=>{
  const destination=new URL(event.currentTarget.href);
  if(event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || destination.origin!==location.origin)return;
  event.preventDefault();openMultiplayer();
});
window.addEventListener('message',async event=>{
  if(event.origin!==location.origin)return;
  if(event.source===frame?.contentWindow && event.data?.type==='starwolf-open-multiplayer')openMultiplayer();
  if(event.source===multiplayer?.contentWindow && event.data?.type==='starwolf-back-to-setup'){
    await multiplayer.contentWindow.STARWOLF_MP?.close();
    multiplayer.contentWindow.STARWOLF_DISPOSE?.();
    multiplayer.remove();multiplayer=null;
    $('setup').hidden=false;$('toolbar').hidden=true;$('game-host').hidden=true;
    document.body.classList.remove('playing');
    if(archives)await readyPlayer();
  }
});
$('save-offline').addEventListener('click',async()=>{
  const removing=!!savedOffline;
  offlineWorking=true;syncActions();
  try {
    if (removing) {
      await removeOffline(base);
      savedOffline=null;
      offlineMessage('Offline copy removed.');
    } else {
      navigator.storage?.persist?.().catch(()=>{});
      savedOffline=await saveOffline(base,manifest,{rom:sourceRom,archives},offlineMessage);
      offlineMessage('Saved on this device. Reopen this page to play offline.');
    }
  } catch (error) {
    offlineMessage(removing?'Offline copy could not be removed.':
      error.name==='QuotaExceededError'?'There is not enough browser storage for the offline copy.':
      'Offline copy could not be saved. Try again while connected.');
  } finally {
    offlineWorking=false;syncActions();
  }
});
async function download() {
  syncPlayedRoster();
  if(!archives||!frame||loading||exporting||sfxWorking||(downloadFormat==='rom'&&!canDownloadRom()))return;
  exporting=true;syncActions();
  try {
    if(downloadFormat==='rom'){
      saveFile(new Blob([await selectedRom()],{type:'application/octet-stream'}),'Starwolf-'+selection.campaign+'.z64');
      return;
    }
    const files=await Promise.all(manifest.download.map(async path=>({name:path,bytes:await fetchVerified(base,path,manifest.files[path])})));
    const prepared={format:'starwolf64-prepared-v1',prepared:true,assetSetSha256:manifest.modAssetSetSha256,selection:validateSelection(selection),archives:[]};
    for(const archive of archives) {
      const path='prepared/'+archive.name;
      files.push({name:path,bytes:archive.bytes});
      prepared.archives.push({name:archive.name,path,size:archive.bytes.length,sha256:archive.sha256||await sha256(archive.bytes)});
    }
    if(canDownloadRom()) {
      const bytes=await selectedRom(),path='prepared/campaign.z64';
      files.push({name:path,bytes});prepared.rom={path,size:bytes.length,sha256:await sha256(bytes)};
    }
    const encode=value=>new TextEncoder().encode(JSON.stringify(value));
    files.push({name:'site.json',bytes:encode(manifest)},{name:'prepared-assets.json',bytes:encode(prepared)});
    const url=URL.createObjectURL(zipStored(files));
    const link=document.createElement('a');link.href=url;link.download='Starwolf-WASM-'+selection.campaign+'-'+manifest.modAssetSetSha256.slice(0,8)+'.zip';
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  } catch(error) {
    $('error').textContent=error.message;$('error').hidden=false;$('play-status').textContent=error.message;
  } finally {exporting=false;syncActions();}
}
$('download').addEventListener('click',download);$('game-download').addEventListener('click',download);
function saveFile(blob,name) {
  const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=name;document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
}
async function downloadExtra() {
  syncPlayedRoster();
  if(!archives||loading||exporting||sfxWorking)return;
  exporting=true;syncActions();
  try {
    const mod=archives.find(a=>a.name==='wolfen.o2r');
    const encode=text=>new TextEncoder().encode(text);
    const files=[{name:'mods/starwolf64.o2r',bytes:mod.bytes},{name:'pilot-preset.json',bytes:encode(JSON.stringify({campaign:selection.campaign,pilots:selection.pilots,CVars:nativeSettings(selection)},null,2))}];
    for(const path of Object.keys(manifest.files).filter(p=>p.startsWith('licenses/characters/')))
      files.push({name:path,bytes:await fetchVerified(base,path,manifest.files[path])});
    files.push({name:'README.txt',bytes:encode('Starwolf character and ship asset pack\n\nPlace mods/starwolf64.o2r in your Starship mods folder. Do not also install another copy of the Wolfen mod.\n\nThis package contains the mod archive, credits and your pilot choices. It does not contain sf64.o2r, a ROM or a game executable. Generate your base assets from your own supported ROM.\n\nThe selected campaign and interactive roster require the matching Starwolf engine. To apply these pilot choices in that build, close the game and copy the CVars entries from pilot-preset.json into the CVars object in starship.cfg.json. Stock Starship cannot load the custom mission code from an O2R; its campaign stays unchanged. The browser and ROM downloads provide their respective campaign engines.\n\nKeep the included character credits with redistributed copies. This package has not been submitted to or approved by GameBanana.\n\nSource: https://github.com/KO0I/starwolf64\nStarship mod format: https://github.com/HarbourMasters/Starship#custom-assets\n')});
    saveFile(zipStored(files),'Starwolf-Starship-mod-pack.zip');
  } catch(error) {$('error').textContent=error.message;$('error').hidden=false;}
  finally {exporting=false;syncActions();}
}
$('download-mod').addEventListener('click',downloadExtra);

let sfxSession,sfxView,sfxAbort,sfxGeneration=0,sfxWorking=false;
window.STARWOLF_SFX={phase:'locked'};
function resetSoundEffects() {
  ++sfxGeneration;sfxAbort?.abort();sfxAbort=null;
  sfxWorking=false;
  sfxView?.remove();sfxView=null;sfxSession?.dispose();sfxSession=null;
  $('sound-effects').disabled=true;$('sfx-status').textContent='';
  window.STARWOLF_SFX={phase:'locked'};
}
$('sound-effects').addEventListener('click',async()=>{
  if(!archives||$('sound-effects').disabled) return;
  if(sfxView) {sfxView.scrollIntoView({behavior:'smooth'});return;}
  const request=++sfxGeneration;
  sfxWorking=true;syncActions();
  sfxAbort=new AbortController();
  $('sound-effects').disabled=true;$('rom').disabled=true;$('play').disabled=true;$('download').disabled=true;
  window.STARWOLF_SFX={phase:'rendering'};
  $('sfx-status').textContent='Preparing sounds from your extracted ROM…';
  try {
    sfxSession=await renderSoundEffects({archives,manifest,base,signal:sfxAbort.signal,
      progress:message=>{$('sfx-status').textContent=message;}});
    if(request!==sfxGeneration){sfxSession.dispose();sfxSession=null;return;}
    sfxView=document.createElement('iframe');sfxView.id='sound-effects-player';
    sfxView.title='Sound effects from your ROM';sfxView.allow='autoplay';
    const loaded=new Promise((resolve,reject)=>{sfxView.onload=resolve;sfxView.onerror=()=>reject(Error('The playlist page could not be opened.'));});
    sfxView.src=new URL('sound-effects.html',base).href;
    $('sound-effects-host').append(sfxView);
    await loaded;
    sfxView.contentWindow.STARSHIP_INSTALL_PLAYLIST(sfxSession.tracks,sfxSession.downloads);
    $('sfx-status').textContent='Sound effects are ready. All audio was generated on this device.';
    window.STARWOLF_SFX={phase:'ready',tracks:sfxSession.tracks.length};
    sfxView.scrollIntoView({behavior:'smooth'});
  } catch(error) {
    if(request!==sfxGeneration)return;
    sfxView?.remove();sfxView=null;sfxSession?.dispose();sfxSession=null;
    $('sfx-status').textContent=error.message;
    window.STARWOLF_SFX={phase:'error',message:error.message};
  } finally {
    if(request===sfxGeneration){
      sfxWorking=false;
      sfxAbort=null;$('sound-effects').disabled=false;$('rom').disabled=preparedMode;
      $('play').disabled=false;$('download').disabled=false;
      syncActions();
    }
  }
});
window.addEventListener('pagehide',resetSoundEffects);
renderSelection();
try {
  if(location.protocol==='file:') {
    status('unavailable','Run the included start.py launcher, then open its localhost link.');
  } else if(!crossOriginIsolated||typeof SharedArrayBuffer==='undefined') {
    status('unavailable','Preparing browser support. If this page does not reload, allow its service worker and reload.');
  } else {
    const response=await fetch(new URL('site.json',base),{cache:'no-cache'});
    if(!response.ok) throw Error('Build information could not be loaded. Reload the page.');
    manifest=await response.json();
    if(manifest.format!=='starwolf64-wasm-site-v1') throw Error('Unsupported build information.');
    const prepared=await (await fetch(new URL('prepared-assets.json',base),{cache:'no-cache'})).json();
    if(prepared.prepared) {
      preparedMode=true;
      document.querySelector('.club-logo').textContent='Your Starwolf game.';
      $('intro').textContent='This copy includes the game and mod assets you prepared in your browser.';
      if(prepared.format!=='starwolf64-prepared-v1'||prepared.assetSetSha256!==manifest.modAssetSetSha256||
          !Array.isArray(prepared.archives)||prepared.archives.some(a=>!a.path.startsWith('prepared/')))
        throw Error('The downloaded game files do not match this player.');
      $('picker').hidden=true;status('preparing','Loading your prepared game');
      selection=prepared.selection?validateSelection(prepared.selection):defaultSelection();
      preparedCampaign=selection.campaign;
      if(prepared.rom)preparedRom=await fetchVerified(base,prepared.rom.path,prepared.rom);
      renderSelection();
      archives=await Promise.all(prepared.archives.map(async a=>({...a,bytes:await fetchVerified(base,a.path,a)})));
      await readyPlayer();
    } else {
      if (offlineSupported) savedOffline=await offlineSnapshot(base).catch(()=>null);
      if (savedOffline) {
        status('preparing','Checking the game saved on this device');
        try {
          const cached=await restoreOffline(savedOffline,manifest);
          if (cached) {
            archives=cached.archives;sourceRom=cached.rom;
            offlineMessage('Saved on this device. Reopen this page to play offline.');
            renderSelection();await readyPlayer();
          } else offlineMessage('The saved copy belongs to an earlier build.');
        } catch (error) {
          archives=sourceRom=null;
          loading=false;
          offlineMessage(error.message);
        }
      }
      if (!archives) {renderSelection();status('selecting','Choose your ROM to prepare the game.');}
    }
  }
} catch(error) {fail(error);}
