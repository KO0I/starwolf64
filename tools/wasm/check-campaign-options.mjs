#!/usr/bin/env node
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {mkdir,mkdtemp,readFile,readdir,realpath,writeFile} from 'node:fs/promises';
import {dirname,extname,resolve,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {inflateRawSync} from 'node:zlib';

const option=name=>{const index=process.argv.indexOf(name);return index<0?undefined:process.argv[index+1];};
if(process.argv.includes('--help')) {
  console.log('Usage: node tools/wasm/check-campaign-options.mjs --site-dir SITE --rom ROM --output DIR [--emulator] [--chromium PATH] [--timeout-ms 180000]\nChecks all three campaign downloads and prepared copies. --emulator additionally starts the CDN-hosted N64 emulator.');
  process.exit(0);
}
assert(option('--rom'),'--rom is required');
const repository=fileURLToPath(new URL('../../',import.meta.url));
const site=await realpath(resolve(option('--site-dir')||resolve(repository,'build/wasm/site')));
const rom=await realpath(resolve(option('--rom')));
const output=resolve(option('--output')||resolve(repository,'build/wasm/campaign-options-check'));
const timeout=Number(option('--timeout-ms')||180000);
assert(Number.isFinite(timeout)&&timeout>0,'Invalid --timeout-ms');
const emulator=process.argv.includes('--emulator');
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const sha256=bytes=>createHash('sha256').update(bytes).digest('hex');
const parse=bytes=>JSON.parse(bytes.toString('utf8'));
const pilots={wolf:0,krystal:2,kami:3,panther:1,leon:4,andrew:5,pigma:6,bill:7,katt:8,vitzy:9};
const defaultPilots=['wolf','krystal','kami','panther'];
const romPilots={wolf:0,krystal:1,kami:2,panther:3,bill:4,katt:5,vitzy:6};
const selections={
  original:{campaign:'original',pilots:['vitzy','katt','bill','wolf']},
  custom:{campaign:'custom',pilots:['bill','bill','bill','bill']},
  reverse:{campaign:'reverse',pilots:['bill','katt','vitzy','bill']},
};
const expectedSettings=selection=>({gOriginalCampaign:Number(selection.campaign==='original'),
  ...Object.fromEntries(selection.pilots.map((pilot,slot)=>['gCrewSlot'+slot,pilots[pilot]]))});
const crcTable=Uint32Array.from({length:256},(_,value)=>{
  for(let bit=0;bit<8;bit++)value=value&1?0xedb88320^(value>>>1):value>>>1;
  return value>>>0;
});
function crc32(bytes) {
  let crc=0xffffffff;
  for(const byte of bytes)crc=crcTable[(crc^byte)&255]^(crc>>>8);
  return (crc^0xffffffff)>>>0;
}
function safeName(name) {
  assert(name&&!name.includes('\\')&&!name.includes(':')&&!name.includes('\0')&&
    name.split('/').every(part=>part&&part!=='.'&&part!=='..'),'Unsafe ZIP path: '+name);
  return name;
}
function unzip(bytes) {
  let end=bytes.length-22;
  while(end>=Math.max(0,bytes.length-65557)&&bytes.readUInt32LE(end)!==0x06054b50)end--;
  assert(end>=0&&bytes.readUInt32LE(end)===0x06054b50,'ZIP directory missing');
  assert.equal(end+22+bytes.readUInt16LE(end+20),bytes.length,'ZIP has trailing data');
  assert.equal(bytes.readUInt16LE(end+4),0,'Multi-disk ZIP unsupported');
  assert.equal(bytes.readUInt16LE(end+6),0,'Multi-disk ZIP unsupported');
  const count=bytes.readUInt16LE(end+10),directorySize=bytes.readUInt32LE(end+12);
  let cursor=bytes.readUInt32LE(end+16),total=0;
  assert(count>0&&count<10000&&cursor+directorySize===end,'Invalid ZIP directory extent');
  const files=new Map();
  for(let index=0;index<count;index++) {
    assert.equal(bytes.readUInt32LE(cursor),0x02014b50,'Bad ZIP directory record');
    const flags=bytes.readUInt16LE(cursor+8),method=bytes.readUInt16LE(cursor+10),crc=bytes.readUInt32LE(cursor+16);
    const compressed=bytes.readUInt32LE(cursor+20),size=bytes.readUInt32LE(cursor+24);
    const nameLength=bytes.readUInt16LE(cursor+28),extraLength=bytes.readUInt16LE(cursor+30),commentLength=bytes.readUInt16LE(cursor+32);
    const offset=bytes.readUInt32LE(cursor+42),name=safeName(bytes.subarray(cursor+46,cursor+46+nameLength).toString('utf8'));
    assert(!files.has(name)&&!(flags&1)&&[0,8].includes(method),'Unsupported or duplicate ZIP entry: '+name);
    assert(size<=256*1024*1024&&(total+=size)<=512*1024*1024,'ZIP is unexpectedly large');
    assert.equal(bytes.readUInt32LE(offset),0x04034b50,'ZIP local header missing');
    const localName=bytes.readUInt16LE(offset+26),localExtra=bytes.readUInt16LE(offset+28);
    assert.equal(bytes.subarray(offset+30,offset+30+localName).toString('utf8'),name,'ZIP filenames disagree');
    const start=offset+30+localName+localExtra;
    assert(start+compressed<=bytes.readUInt32LE(end+16),'ZIP data overlaps directory');
    const data=method===0?bytes.subarray(start,start+compressed):inflateRawSync(bytes.subarray(start,start+compressed),{maxOutputLength:size});
    assert.equal(data.length,size,'ZIP entry size: '+name);assert.equal(crc32(data),crc,'ZIP entry CRC: '+name);
    files.set(name,data);cursor+=46+nameLength+extraLength+commentLength;
  }
  assert.equal(cursor,end,'ZIP directory length mismatch');
  return files;
}
async function extract(files,directory) {
  for(const [name,bytes] of files) {
    const target=resolve(directory,safeName(name));
    assert(target.startsWith(directory+sep),'ZIP extraction escaped output');
    await mkdir(dirname(target),{recursive:true});await writeFile(target,bytes);
  }
}
await mkdir(output,{recursive:true});
await mkdir(resolve(output,'downloads'),{recursive:true});
const manifest=parse(await readFile(resolve(site,'site.json')));
assert.equal(manifest.format,'starwolf64-wasm-site-v1');
assert(manifest.romDownloads?.original&&manifest.romDownloads?.reverse,'Export the site with both Original and Reverse ROM downloads');
const reverseChoice=manifest.romDownloads.reverse;
const reversePatch=parse(await readFile(resolve(site,safeName(reverseChoice.patch))));
const reverseDescriptor=reverseChoice.pilotPreset;
assert.equal(reverseDescriptor?.byte_length,12);assert.equal(reverseDescriptor?.pilot_ids_offset,8);
assert(Number.isSafeInteger(reverseDescriptor.rom_offset)&&reverseDescriptor.rom_offset>=0x101000);
const baseRomHash=sha256(await readFile(rom));
const mounts=new Map([['site',site]]),requests=[];
const types={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.wasm':'application/wasm','.png':'image/png','.jpg':'image/jpeg'};
const server=createServer(async(request,response)=>{
  requests.push({method:request.method,url:request.url});
  response.setHeader('Cross-Origin-Opener-Policy','same-origin');
  response.setHeader('Cross-Origin-Embedder-Policy','require-corp');
  try {
    const pieces=decodeURIComponent(new URL(request.url,'http://localhost').pathname).split('/').filter(Boolean);
    const mount=mounts.get(pieces.shift());assert(mount);
    const path=await realpath(resolve(mount,pieces.join('/')||'index.html'));
    assert(path.startsWith(mount+sep));
    const bytes=await readFile(path);
    response.writeHead(200,{'Content-Type':types[extname(path)]||'application/octet-stream','Content-Length':bytes.length});
    response.end(bytes);
  } catch {response.writeHead(404).end();}
});
const report={status:'incomplete',site,romSha256:baseRomHash,emulatorRequested:emulator,downloads:[],prepared:{},native:{},errors:[],console:[],downloadEvents:[]};
let chrome,ws,call,origin,failure;
const pending=new Map();
try {
  await new Promise((done,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',done);});
  origin=`http://127.0.0.1:${server.address().port}`;
  const profile=await mkdtemp(resolve(output,'chrome-'));
  chrome=spawn(option('--chromium')||'/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage',
    '--use-angle=swiftshader','--enable-unsafe-swiftshader','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
  const debuggerUrl=await new Promise((done,reject)=>{
    let stderr='';const timer=setTimeout(()=>reject(Error('Chromium startup timed out: '+stderr)),15000);
    chrome.once('error',error=>{clearTimeout(timer);reject(error);});
    chrome.once('exit',code=>{clearTimeout(timer);reject(Error('Chromium exited: '+code));});
    chrome.stderr.on('data',data=>{stderr=(stderr+data).slice(-12000);const match=stderr.match(/DevTools listening on (ws:\/\/\S+)/);if(match){clearTimeout(timer);done(match[1]);}});
  });
  const debugOrigin='http://'+new URL(debuggerUrl).host;
  const targets=await(await fetch(debugOrigin+'/json/list')).json();
  const target=targets.find(entry=>entry.type==='page');assert(target,'Chromium has no page');
  ws=new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((done,reject)=>{ws.onopen=done;ws.onerror=reject;});
  let sequence=0;
  ws.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.id) {
      const request=pending.get(message.id);if(!request)return;
      pending.delete(message.id);clearTimeout(request.timer);
      message.error?request.reject(Error(JSON.stringify(message.error))):request.done(message.result);
    } else if(message.method==='Runtime.exceptionThrown')report.errors.push(message.params.exceptionDetails);
    else if(message.method==='Runtime.consoleAPICalled') {
      const text=message.params.args.map(arg=>arg.value??arg.description).join(' ');
      report.console.push(text);if(report.console.length>150)report.console.shift();
      if(message.params.type==='error')report.errors.push({console:text});
    } else if(message.method.startsWith('Browser.download'))report.downloadEvents.push({method:message.method,...message.params});
  };
  ws.onclose=()=>{for(const request of pending.values()){clearTimeout(request.timer);request.reject(Error('CDP disconnected'));}pending.clear();};
  call=(method,params={})=>new Promise((done,reject)=>{
    const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timed out: '+method));},30000);
    pending.set(id,{done,reject,timer});ws.send(JSON.stringify({id,method,params}));
  });
  await call('Runtime.enable');await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:1000,deviceScaleFactor:1,mobile:false});
  await call('Page.addScriptToEvaluateOnNewDocument',{source:`
    window.__campaignCheckBlobs=new Map();
    const createObjectURL=URL.createObjectURL.bind(URL);
    URL.createObjectURL=blob=>{const url=createObjectURL(blob);if(window!==top&&blob.size===${reversePatch.target.size})window.__campaignCheckBlobs.set(url,blob);return url;};
  `});
  const value=async(expression,gesture=false)=>{
    const result=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:gesture});
    if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const wait=async(expression,predicate,label,duration=timeout)=>{
    let last;const deadline=Date.now()+duration;
    while(Date.now()<deadline) {
      assert.equal(report.errors.length,0,'Browser errors during '+label+': '+JSON.stringify(report.errors.slice(-3)));
      last=await value(expression);
      if(predicate(last))return last;
      const error=await value(`(()=>{const node=document.getElementById('error');return (node&&!node.hidden&&node.textContent)||document.querySelector('#game')?.contentWindow?.STARSHIP_GAME_ERROR||null;})()`);
      if(error)throw Error(label+': '+error);
      await sleep(100);
    }
    throw Error(label+' timed out: '+JSON.stringify(last));
  };
  const ready=()=>wait('window.STARWOLF_PREPARATION',state=>state?.phase==='ready','player preparation');
  const screenshot=async name=>{
    if(/selected|duplicates|mobile/.test(name))await value(`document.querySelector('#campaign-setup').scrollIntoView({block:'start'})`);
    const shot=await call('Page.captureScreenshot',{format:'png'});await writeFile(resolve(output,name+'.png'),Buffer.from(shot.data,'base64'));
  };
  const navigate=async(path,phase)=>{
    await call('Page.navigate',{url:origin+path});
    await wait('({path:location.pathname,state:window.STARWOLF_PREPARATION})',entry=>entry.path===path&&entry.state?.phase===phase,'open '+path);
  };
  const ui=()=>value(`({campaign:document.querySelector('#campaign').value,pilots:[...document.querySelectorAll('#pilots select')].map(node=>node.value),campaignDisabled:document.querySelector('#campaign').disabled,romDisabled:document.querySelector('#download').disabled})`);
  const choose=async(selector,selected,prepared=false)=>{
    await value(`(()=>{const node=document.querySelector(${JSON.stringify(selector)});if(!node||node.disabled)throw Error('Selection unavailable: '+${JSON.stringify(selector)});node.value=${JSON.stringify(selected)};if(node.value!==${JSON.stringify(selected)})throw Error('Option unavailable');node.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    if(prepared)await ready();
  };
  const lineup=async(selection,prepared)=>{
    for(let slot=0;slot<4;slot++)await choose('#pilot-'+slot,selection.pilots[slot],prepared);
    const actual=await ui();assert.equal(actual.campaign,selection.campaign);assert.deepEqual(actual.pilots,selection.pilots);
  };
  const download=async(selector,label,suffix)=>{
    console.log('Downloading '+label);
    const directory=await mkdtemp(resolve(output,'downloads',label+'-'));
    await call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:directory,eventsEnabled:true});
    await value(`(()=>{const button=document.querySelector(${JSON.stringify(selector)});if(!button||button.disabled)throw Error('Download unavailable');button.click();})()`,true);
    let path;const deadline=Date.now()+timeout;
    while(Date.now()<deadline) {
      const completed=(await readdir(directory)).filter(name=>name.endsWith(suffix));
      if(completed.length){assert.equal(completed.length,1);path=resolve(directory,completed[0]);break;}
      const error=await value(`document.querySelector('#error')?.hidden?null:document.querySelector('#error')?.textContent`);
      if(error)throw Error(error);
      await sleep(100);
    }
    assert(path,'Download timed out: '+label);
    const bytes=await readFile(path);assert(bytes.length>0);
    report.downloads.push({label,path,size:bytes.length,sha256:sha256(bytes)});
    await wait(`!document.querySelector(${JSON.stringify(selector)}).disabled`,Boolean,label+' button recovery');
    return bytes;
  };
  const preparedCopy=async campaign=>{
    await choose('#download-format','pc');
    const files=unzip(await download('#download',campaign+'-browser','.zip'));
    const metadata=parse(files.get('prepared-assets.json'));
    assert.equal(metadata.prepared,true);assert.deepEqual(metadata.selection,selections[campaign]);
    assert.equal(metadata.assetSetSha256,manifest.modAssetSetSha256);
    assert.equal(metadata.archives.length,3);
    if(campaign==='custom'){assert(!metadata.rom,'Unsupported ROM included with a native custom roster');assert(![...files.keys()].some(name=>/\.(?:z64|v64|n64)$/i.test(name)));}
    for(const archive of metadata.archives) {
      const bytes=files.get(archive.path);assert(bytes,'Prepared archive missing: '+archive.path);
      assert.equal(bytes.length,archive.size);assert.equal(sha256(bytes),archive.sha256);
    }
    assert(files.has('runtime/Starship.wasm')&&files.has('start.py'),'Prepared game runtime/launcher missing');
    if(metadata.rom){const bytes=files.get(metadata.rom.path);assert.equal(bytes.length,metadata.rom.size);assert.equal(sha256(bytes),metadata.rom.sha256);}
    const directory=resolve(output,'unpacked',campaign);await extract(files,directory);mounts.set(campaign,directory);
    report.prepared[campaign]={selection:metadata.selection,archives:metadata.archives,rom:metadata.rom,directory,files:files.size};
    await choose('#download-format','rom');
  };
  const checkCartridgeRoster=(bytes,selection)=>{
    for(const [slot,rows] of manifest.romDownloads[selection.campaign].rosterSlots.entries()){
      const pilot=selection.pilots[slot];
      const hue=selection.pilots.slice(0,slot).filter(key=>key===pilot).length;
      for(const {offset,size,sources,defaultSource,defaultSourcePilots,rowBytes=size,stride=rowBytes} of rows){
        const authoredCrew=defaultSourcePilots??(selection.campaign==='reverse'?defaultPilots:['wolf','panther','krystal','kami']);
        const groupMatches=selection.pilots.every((pilot,slot)=>pilot===authoredCrew[slot]);
        const source=groupMatches&&defaultSource!==undefined?defaultSource:sources[pilot][hue];
        for(let pos=source,dest=offset;pos<source+size;pos+=rowBytes,dest+=stride) {
          assert(bytes.subarray(dest,dest+rowBytes).equals(bytes.subarray(pos,pos+rowBytes)),
            'Incorrect cartridge asset for '+pilot+' in slot '+slot+' at '+dest);
        }
      }
    }
  };
  const checkReverseBytes=bytes=>{
    assert.equal(bytes.length,reversePatch.target.size,'Reverse target size');
    assert.equal(bytes.readUInt32BE(0),0x80371240,'Reverse ROM byte order');
    for(const label of ['PINKTON %d\0','PINKTON\0'])assert(bytes.includes(Buffer.from(label)),'Reverse Bolse name is missing');
    assert(reverseDescriptor.rom_offset+12<=bytes.length,'Reverse descriptor extent');
    assert.equal(bytes.readUInt32BE(reverseDescriptor.rom_offset),0x4350494c,'Reverse pilot descriptor signature');
    assert.equal(bytes.readUInt32BE(reverseDescriptor.rom_offset+4),1,'Reverse pilot descriptor version');
    assert.deepEqual([...bytes.subarray(reverseDescriptor.rom_offset+8,reverseDescriptor.rom_offset+12)],selections.reverse.pilots.map(key=>romPilots[key]));
  };
  const reverseHandoff=async expectedHash=>{
    const installed=await value(`(async()=>{const w=document.querySelector('#game').contentWindow;const blob=[...w.__campaignCheckBlobs.values()].find(blob=>blob.size===${reversePatch.target.size});if(!blob)return null;const bytes=new Uint8Array(await blob.arrayBuffer());const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));return {size:bytes.length,sha256:[...hash].map(n=>n.toString(16).padStart(2,'0')).join(''),ids:[...bytes.slice(${reverseDescriptor.rom_offset+8},${reverseDescriptor.rom_offset+12})],started:!!w.EJS_gameUrl};})()`);
    assert(installed,'Reverse iframe received no ROM Blob');assert.equal(installed.size,reversePatch.target.size);
    assert.equal(installed.sha256,expectedHash);assert.deepEqual(installed.ids,selections.reverse.pilots.map(key=>romPilots[key]));
    assert.equal(installed.started,false,'Emulator started before Play');return installed;
  };
  await navigate('/site/index.html','selecting');
  report.options=await value(`({campaigns:[...document.querySelector('#campaign').options].map(option=>option.value),pilots:[...document.querySelectorAll('#pilots select')].map(select=>[...select.options].map(option=>option.value))})`);
  assert.deepEqual(report.options.campaigns,['original','custom','reverse']);assert.equal(report.options.pilots.length,4);
  for(const choices of report.options.pilots)assert.deepEqual(choices,Object.keys(pilots));
  assert.deepEqual((await ui()).pilots,defaultPilots);
  const roleLabels=await value(`[...document.querySelectorAll('#pilots label')].map(label=>label.firstChild.textContent)`);
  assert.deepEqual(roleLabels,["Pilot 1 · Fox's role","Pilot 2 · Peppy's role","Pilot 3 · Slippy's role","Pilot 4 · Falco's role"]);
  for(const campaign of ['custom','reverse','original']){
    await choose('#campaign',campaign);assert.deepEqual((await ui()).pilots,defaultPilots);
  }
  await choose('#campaign','original');await choose('#pilot-0','leon');await choose('#pilot-1','leon');
  assert.deepEqual((await ui()).pilots.slice(0,2),['leon','leon']);
  await choose('#campaign','custom');assert.equal((await ui()).campaign,'custom');
  await choose('#campaign','original');
  assert.equal(await value('!!document.querySelector("#game")'),false,'Game loaded before ROM preparation');
  const document=await call('DOM.getDocument');const input=await call('DOM.querySelector',{nodeId:document.root.nodeId,selector:'#rom'});
  await call('DOM.setFileInputFiles',{nodeId:input.nodeId,files:[rom]});await ready();
  assert.equal((await ui()).romDisabled,false,'Default Original crew should support ROM download');
  await lineup(selections.original,true);
  assert.equal((await ui()).romDisabled,false,'Selected story crew should be downloadable');
  const storyRom=await download('#download','main-game','.z64');
  checkCartridgeRoster(storyRom,selections.original);
  await screenshot('original-selected');await preparedCopy('original');
  const modFiles=unzip(await download('#download-mod','mod-pack','.zip'));
  assert(modFiles.has('mods/starwolf64.o2r')&&modFiles.has('README.txt')&&modFiles.has('pilot-preset.json'));
  const credits=[...modFiles.keys()].filter(name=>name.startsWith('licenses/characters/'));
  assert(credits.length>=3&&credits.some(name=>name.endsWith('CREDITS.md')),'Character credits missing');
  const modPreset=parse(modFiles.get('pilot-preset.json'));
  assert.deepEqual(modPreset.pilots,selections.original.pilots);assert.equal(modPreset.campaign,'original');
  assert.deepEqual(modPreset.CVars,expectedSettings(selections.original));
  const nativeArchives=report.prepared.original.archives;
  assert.equal(sha256(modFiles.get('mods/starwolf64.o2r')),nativeArchives.find(item=>item.name==='wolfen.o2r').sha256);
  for(const [name,bytes] of modFiles) {
    assert(!/(^|\/)sf64\.o2r$|\.(?:z64|v64|n64|wasm|exe)$/i.test(name),'Base game/runtime included in mod pack: '+name);
    assert.notEqual(sha256(bytes),baseRomHash,'Base ROM included under another name');
    assert.notEqual(sha256(bytes),nativeArchives.find(item=>item.name==='sf64.o2r').sha256,'Base archive included under another name');
  }
  report.modPack={files:[...modFiles.keys()],credits,preset:modPreset};
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert(await value('document.documentElement.scrollWidth<=innerWidth'),'Campaign controls overflow the mobile viewport');
  await screenshot('campaign-mobile');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:1000,deviceScaleFactor:1,mobile:false});
  await lineup({campaign:'original',pilots:defaultPilots},true);
  const originalBytes=await download('#download','original-rom','.z64');
  assert.equal(sha256(originalBytes),manifest.romDownloads.original.target.sha256,'Original ROM download differs from its build');
  if(manifest.romDownloads.original.pilotPreset) {
    await lineup({campaign:'original',pilots:['wolf','wolf','kami','panther']},true);
    assert.equal(await value(`document.querySelectorAll('#pilots .pilot-color')[1].style.filter`),'hue-rotate(90deg)','Original cartridge duplicate hue');
    await choose('#download-format','pc');
    assert.equal(await value(`document.querySelectorAll('#pilots .pilot-color')[1].style.filter`),'hue-rotate(90deg)','PC preview should use native duplicate hues');
    await choose('#download-format','rom');
    const customized=await download('#download','original-rom-pilots','.z64');
    const offset=manifest.romDownloads.original.pilotPreset.rom_offset+8;
    assert.deepEqual([...customized.subarray(offset,offset+4)],[0,0,2,3]);
    checkCartridgeRoster(customized,{campaign:'original',pilots:['wolf','wolf','kami','panther']});
    assert(!customized.equals(originalBytes),'Custom lineup returned the default cartridge');
  }
  await choose('#campaign','custom',true);await lineup(selections.custom,true);
  assert.equal((await ui()).romDisabled,true,'Custom forward should not offer a cartridge ROM');
  assert.equal(await value(`new Set([...document.querySelectorAll('#pilots .pilot-color')].map(chip=>chip.style.cssText)).size`),4,'Duplicate pilot colors are indistinguishable');
  await screenshot('custom-duplicates');await preparedCopy('custom');
  await choose('#campaign','reverse',true);
  const cartridgeOptions=await value(`[...document.querySelectorAll('#pilots select')].map(select=>[...select.options].map(option=>option.value))`);
  for(const choices of cartridgeOptions)assert.deepEqual([...choices].sort(),Object.keys(romPilots).sort());
  await lineup(selections.reverse,true);assert.equal((await ui()).romDisabled,false);
  const reverseBytes=await download('#download','reverse-rom','.z64');checkReverseBytes(reverseBytes);checkCartridgeRoster(reverseBytes,selections.reverse);
  const reverseHash=sha256(reverseBytes);report.reverse={targetSize:reverseBytes.length,sha256:reverseHash,pilotPreset:reverseDescriptor,handoff:await reverseHandoff(reverseHash)};
  await screenshot('reverse-selected');await preparedCopy('reverse');
  for(const campaign of ['original','custom','reverse']) {
    console.log('Reopening prepared '+campaign);
    await value(`localStorage.setItem('starwolf-campaign-setup',JSON.stringify({campaign:'custom',pilots:['wolf','panther','krystal','kami']}));localStorage.setItem('starship-roster','[0,1,2,3]');`);
    await navigate('/'+campaign+'/index.html','ready');
    const actual=await ui();assert.equal(actual.campaign,campaign);assert.deepEqual(actual.pilots,selections[campaign].pilots);assert(actual.campaignDisabled,'Prepared campaign must remain tied to its engine/assets');
    assert(await value(`document.querySelector('#picker').hidden`),'Prepared copy requested the base ROM again');
    if(campaign==='original') {
      await lineup({campaign:'original',pilots:defaultPilots},true);
      assert.equal((await ui()).romDisabled,false,'Prepared Original cartridge could not be customized again');
      const restored=await download('#download','original-restored','.z64');
      assert.equal(sha256(restored),sha256(originalBytes),'Re-selecting the original crew did not restore its assets');
      await lineup(selections.original,true);
    }
    if(campaign==='reverse') {
      report.reverse.reopenedHandoff=await reverseHandoff(reverseHash);
      assert.equal(report.prepared.reverse.rom.sha256,reverseHash);
      if(emulator) {
        await value('document.querySelector("#play").click()',true);
        await wait('document.querySelector("#game")?.contentWindow?.STARSHIP_EMULATOR_READY',Boolean,'N64 emulator startup');
        report.reverse.emulatorStarted=true;await screenshot('reverse-emulator');
      }
      continue;
    }
    if(campaign==='custom')await choose('#download-format','pc');
    await value('document.querySelector("#play").click()',true);
    const snapshot=()=>`(()=>{const w=document.querySelector('#game')?.contentWindow;if(!w)return null;return {game:w.STARSHIP_GAME_STATE,roster:w.STARSHIP_ROSTER,error:w.STARSHIP_GAME_ERROR,isolated:w.crossOriginIsolated};})()`;
    let state=await wait(snapshot(),state=>state?.game?.gameState===2&&state.game.frames>=40&&state.roster?.ready,'native '+campaign+' title and roster');
    const expectedPilots=selections[campaign].pilots.map(pilot=>pilots[pilot]);
    assert.deepEqual(state.roster.pilots,expectedPilots,'Native roster differs from selected pilots');
    assert.deepEqual(state.roster.hues,selections[campaign].pilots.map((pilot,slot)=>selections[campaign].pilots.slice(0,slot).filter(prior=>prior===pilot).length));
    assert(state.isolated&&state.game.onWorker,'Native game is not using the shared-memory worker');
    const cvars=await value(`JSON.parse(document.querySelector('#game').contentWindow.Module.FS.readFile('/starship.cfg.json',{encoding:'utf8'})).CVars`);
    for(const [key,expected] of Object.entries(expectedSettings(selections[campaign])))assert.equal(cvars[key],expected,'Launch CVar '+key);
    const firstFrame=state.game.frames;
    state=await wait(snapshot(),next=>next?.game?.frames>=firstFrame+30,'native '+campaign+' continues rendering');
    assert.deepEqual(state.roster.pilots,expectedPilots,'Native roster changed after launch');
    report.native[campaign]={...state,settings:expectedSettings(selections[campaign]),advancedFrames:state.game.frames-firstFrame};
    await screenshot(campaign+'-native');
    if(campaign==='custom') {
      const setButtons=buttons=>value(`document.querySelector('#game').contentWindow.Module._Wasm_SetControllerState(${buttons},0,0)`);
      const press=async(button,applied,label)=>{
        await setButtons(button);
        try {await wait(snapshot(),applied,label);}
        finally {await setButtons(0);}
      };
      await wait(snapshot(),next=>next.game.gameFrame>=40,'title accepts input');
      if(state.game.titleCutscene!==0)
        await press(0x1000,next=>next.game.titleCutscene===0,'skip to the title roster');
      const title=await value(snapshot());
      await wait(snapshot(),next=>next.game.frames>=title.game.frames+45,'roster input unlock');
      await press(0x0100,next=>next.roster.selected===1,'select the Peppy role on the title screen');
      await press(0x0800,next=>next.roster.pilots[1]===pilots.katt,'change Bill to Katt');
      const played={campaign,pilots:['bill','katt','bill','bill']};
      const files=unzip(await download('#game-download','in-game-roster','.zip'));
      assert.deepEqual(parse(files.get('prepared-assets.json')).selection,played,'Toolbar download lost the in-game pilot change');
      assert.deepEqual((await ui()).pilots,played.pilots,'Setup lost the in-game pilot change');
      const packed=resolve(output,'unpacked','in-game-roster');
      await extract(files,packed);mounts.set('in-game-roster',packed);
      await navigate('/in-game-roster/index.html','ready');
      await value('document.querySelector("#play").click()',true);
      const restored=await wait(snapshot(),next=>next?.roster?.ready&&next.game.frames>=40,'reopen title-edited crew');
      assert.deepEqual(restored.roster.pilots,played.pilots.map(key=>pilots[key]));
      assert.deepEqual(restored.roster.hues,[0,0,1,2]);
      report.playedDownload=played;
    }
  }
  assert(requests.every(request=>['GET','HEAD'].includes(request.method)),'Local ROM data was submitted to the server');
  assert.equal(report.errors.length,0,'Browser reported errors');report.status='pass';
  console.log('PASS campaign choices, duplicate pilots, downloads, prepared-copy restoration, native frames, and reverse ROM handoff');
} catch(error) {
  failure=String(error.stack||error);report.status='fail';report.failure=failure;process.exitCode=1;console.error(failure);
  if(call)try{const shot=await call('Page.captureScreenshot',{format:'png'});await writeFile(resolve(output,'failure.png'),Buffer.from(shot.data,'base64'));}catch{}
} finally {
  report.requests=requests;await writeFile(resolve(output,'result.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();for(const request of pending.values()){clearTimeout(request.timer);request.reject(Error('Check finished'));}pending.clear();
  if(chrome&&chrome.exitCode===null){chrome.kill('SIGTERM');await Promise.race([new Promise(done=>chrome.once('exit',done)),sleep(2000)]);if(chrome.exitCode===null)chrome.kill('SIGKILL');}
  server.closeAllConnections();if(server.listening)await new Promise(done=>server.close(done));
}
