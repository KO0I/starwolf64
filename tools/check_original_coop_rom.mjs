import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';

const args=process.argv.slice(2), option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-original-coop.z64'));
const output=resolve(option('--output','build/rom/original-coop-proof'));
const solo=args.includes('--solo'), players=solo?1:Number(option('--players','2'));
const expansionOption=option('--expansion-option','enabled');
assert(['enabled','disabled'].includes(expansionOption),'--expansion-option must be enabled or disabled');
assert(solo||[2,3,4].includes(players),'--players must be 2, 3, or 4');
const bytes=await readFile(rom), meta=JSON.parse(await readFile(option('--build-report',rom.replace(/\.z64$/,'.json')),'utf8'));
const symbols={...meta.symbols,...meta.campaign_symbols};
assert(symbols.gCoopPlayers,'Metadata missing gCoopPlayers');
const ramModule=await readFile(new URL('../browser/crew-chatter.mjs',import.meta.url));
// Retail planet IDs and the first four words of every stock route row.
const routes=[[0,9,0,5],[0,0,12,5],[0,12,4,5],[0,4,10,5],[0,10,2,5],[0,6,4,5],[0,7,2,5],[0,3,2,5],[0,2,13,5],[1,5,6,5],[1,6,14,5],[1,14,7,5],[1,4,7,5],[1,12,14,5],[1,8,7,5],[2,9,5,5],[2,5,11,5],[2,11,8,5],[2,8,3,5],[2,3,1,5],[2,7,1,5],[2,1,13,5],[3,0,6,5],[4,4,3,10]];
const html=`<!doctype html><meta charset="utf-8"><title>Original co-op test</title><div id="game"></div><script>
window.EJS_player='#game';window.EJS_core='parallel_n64';window.EJS_gameUrl='/game.z64';
window.EJS_pathtodata='https://cdn.emulatorjs.org/4.2.3/data/';window.EJS_startOnLoaded=true;
window.EJS_threads=true;window.EJS_disableLocalStorage=true;window.EJS_defaultOptions={'parallel-n64-disable_expmem':'${expansionOption}','virtual-gamepad':'disabled'};
window.EJS_defaultControls={0:{},1:{},2:{},3:{}};
</script><script type="module">import {findRadioRam} from '/ram.mjs';window.findRadioRam=findRadioRam;</script><script src="https://cdn.emulatorjs.org/4.2.3/data/loader.js"></script>`;
const report={rom,rom_sha256:createHash('sha256').update(bytes).digest('hex'),core:'parallel_n64',expansion_option:expansionOption,players,solo,
  ram_writes:false,controller_inputs_only:true,hardware_verified:false,scope:'Controller-driven title, map, Corneria flight, individual steering, firing and bombs; route rows checked on the original map. Emulator only; no hardware test.',samples:[],passed:false};
await mkdir(output,{recursive:true});
const server=createServer((req,res)=>{
  res.setHeader('Cross-Origin-Opener-Policy','same-origin');res.setHeader('Cross-Origin-Embedder-Policy','require-corp');res.setHeader('Cache-Control','no-store');
  const path=new URL(req.url,'http://localhost').pathname;
  const item=path==='/'?[html,'text/html']:path==='/game.z64'?[bytes,'application/octet-stream']:path==='/ram.mjs'?[ramModule,'text/javascript']:null;
  if(!item){res.writeHead(404);res.end();return;}res.setHeader('Content-Type',item[1]);res.end(item[0]);
});
let chrome,ws,call,evaluate,state;
const browserLog=[],sleep=ms=>new Promise(r=>setTimeout(r,ms));
try {
  await new Promise((yes,no)=>{server.once('error',no);server.listen(0,'127.0.0.1',yes);});
  const profile=await mkdtemp(join(output,'chrome-'));
  chrome=spawn('/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
  let port;
  for(let i=0;i<100;i++){try{port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break;}catch{}await sleep(100);}
  assert(port,'Chromium did not start');
  const targets=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((yes,no)=>{ws.onopen=yes;ws.onerror=no;});
  let seq=0;const pending=new Map();
  ws.onmessage=e=>{const m=JSON.parse(e.data),p=pending.get(m.id);if(m.method==='Runtime.exceptionThrown'||m.method==='Log.entryAdded')browserLog.push(m);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);};
  call=(method,params={})=>new Promise((yes,no)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);no(Error('CDP timeout '+method));},30000);pending.set(id,{resolve:yes,reject:no,timer});ws.send(JSON.stringify({id,method,params}));});
  evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
  await call('Runtime.enable');await call('Page.enable');await call('Log.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:960,height:760,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:`http://127.0.0.1:${server.address().port}`});
  let ready=false;
  for(let i=0;i<180;i++){try{ready=await evaluate('!!(window.EJS_emulator?.started&&EJS_emulator.gameManager?.Module?.HEAPU8&&window.findRadioRam)');}catch{}if(ready)break;await sleep(500);}
  assert(ready,'Emulator did not boot');
  let located=false;
  for(let i=0;i<100;i++){located=await evaluate('(()=>{const b=findRadioRam(EJS_emulator.gameManager.Module.HEAPU8);if(b===null)return false;window.testRam=b;return true;})()');if(located)break;await sleep(100);}
  assert(located,'RDRAM signature not found');
  await evaluate(`(()=>{window.testSymbols=${JSON.stringify(symbols)};window.testState=()=>{
    const d=new DataView(EJS_emulator.gameManager.Module.HEAPU8.buffer,testRam),w=a=>d.getUint32(a&0x1fffffff,true),f=a=>d.getFloat32(a&0x1fffffff,true),b=a=>d.getUint8((a&0x1fffffff)^3),h=a=>d.getUint16((a&0x1fffffff)^2,true),p=w(0x80178280)&0x1fffffff;
    return {titleCutscene:w(0x801b82c4),mem:w(0x318),magic:w(0x80720000),boots:w(0x80720004),updates:w(0x80720008),hookError:w(0x8072000c),game:w(0x80177834),play:w(0x80177854),frame:w(0x80177db0),level:w(0x80178234),versus:w(0x801778e8),cams:w(0x801778a8),map:w(0x801cd944),mapInitialized:w(0x80177b40),mission:w(0x80177b48),current:w(0x801cd954),next:w(0x801cd958),coop:w(testSymbols.gCoopPlayers),bombs:Array.from({length:4},(_,i)=>w(0x80177da0+i*4)),graphics:testSymbols.gCoopGraphicsUsage?Array.from({length:3},(_,i)=>w(testSymbols.gCoopGraphicsUsage+i*4)):null,
      routes:Array.from({length:24},(_,i)=>Array.from({length:4},(_,j)=>w(0x801afd18+i*28+j*4))),players:p>0&&p<0x800000?Array.from({length:4},(_,i)=>{const q=p+i*0x4e0;return {state:w(q+0x1c8),x:f(q+0x74),roll:f(q+0xec)};}):[],shots:Array.from({length:16},(_,i)=>{const q=0x80174050+i*0x70;return {status:b(q),id:h(q+2),source:w(q+0x68)};}).filter(s=>s.status)};
  };})()`);
  state=()=>evaluate('testState()');
  const shot=async name=>{const image=await call('Page.captureScreenshot',{format:'png'});const data=Buffer.from(image.data,'base64');await writeFile(join(output,name+'.png'),data);return createHash('sha256').update(data).digest('hex');};
  const sample=async label=>{const s=await state();report.samples.push({label,...s});console.log(label,JSON.stringify({game:s.game,play:s.play,level:s.level,frame:s.frame,coop:s.coop,map:s.map,current:s.current,next:s.next,bombs:s.bombs}));await shot(label);return s;};
  const input=(p,b,v)=>evaluate(`EJS_emulator.gameManager.simulateInput(${p},${b},${v})`);
  const tap=async(p,b)=>{await input(p,b,b>=16?32767:1);await sleep(180);await input(p,b,0);await sleep(700);};
  const until=async(pred,label,ms=60000)=>{const end=Date.now()+ms;let s;while(Date.now()<end){s=await state();if(pred(s))return s;await sleep(100);}throw Error(label+': '+JSON.stringify(s));};
  if(args.includes('--downloaded-roster')) {
    // Compare the roots consumed by retail title/cockpit code with the chosen models in the cartridge.
    const roots=Array.from({length:4},(_,i)=>{
      const offset=bytes.readUInt32BE(bytes.length-32+i*8);
      return Array.from({length:4},(_,j)=>bytes.readUInt32BE(offset+j*4));
    });
    const title=await until(s=>s.game===2&&s.frame>45,'Title accepts controller input');
    if(title.titleCutscene!==0)await tap(0,3);
    const lineup=await until(s=>s.game===2&&s.titleCutscene===0,'Selected title lineup');
    await until(s=>s.game===2&&s.frame>=lineup.frame+45,'Selected characters rendered');
    const loaded=await evaluate(`(()=>{const d=new DataView(EJS_emulator.gameManager.Module.HEAPU8.buffer,testRam),
      word=address=>d.getUint32(address&0x1fffffff,true);
      return [0,1,3,2].map((face,i)=>[...Array.from({length:3},(_,j)=>word(0x801ada00+12*i+4*j)),word(0x800ca26c+4*face)]);})()`);
    assert.deepEqual(loaded,roots,'The title or cockpit still uses a fixed crew');
    report.rosterRoots=loaded;
    await shot('selected-title');
  }
  for(let i=0;i<60;i++){const s=await state();if(s.game===3)break;if(s.game===2)await tap(0,3);await sleep(750);}
  const main=await until(s=>s.game===3,'Main menu');assert.equal(main.mem,0x800000,'Expansion RAM is not enabled');await sleep(3000);await sample('main-menu');
  if(solo)await tap(0,0);
  else {await tap(0,18);await tap(0,18);await tap(0,0);await sleep(2500);await sample('versus-menu');for(let i=0;i<3;i++)await tap(0,18);await tap(0,0);await sample('coop-lobby');for(let n=2;n<players;n++)await tap(0,16);await tap(0,0);}
  const map=await until(s=>s.game===4&&s.mapInitialized===2&&s.coop===(solo?0:players),'Original campaign map');await sample('corneria-map');
  assert.equal(map.magic,0x4f474350,'Original campaign hook did not boot');assert.equal(map.hookError,0);assert.equal(map.mission,0);assert.equal(map.current,9,'First mission must be Corneria');assert.deepEqual(map.routes,routes,'Map route rows differ from retail forward routes');report.retail_route_rows_verified=24;
  const deadline=Date.now()+180000;
  while(Date.now()<deadline){const s=await state();if(s.game===7&&s.play===2&&s.players[0]?.state===3&&(solo||s.cams===4))break;if(s.game===4)await tap(0,s.map===0?3:0);else if(s.game===7)await tap(0,3);await sleep(500);}
  const active=await sample('corneria-active');assert.equal(active.game,7);assert.equal(active.play,2);assert.equal(active.level,0,'Expected Corneria');assert.equal(active.versus,0);assert.equal(active.coop,solo?0:players);assert.equal(active.hookError,0);assert(active.players.slice(0,players).every(p=>p.state===3));
  await until(s=>s.frame>active.frame+40,'Flight advancing');const beforeImage=await shot('flight-before');await until(s=>s.frame>active.frame+100,'Flight graphics advancing');const afterImage=await shot('flight-after');assert.notEqual(beforeImage,afterImage,'Gameplay image did not update');
  for(let p=0;p<players;p++){
    await sleep(1200);const before=await state();await input(p,16,32767);await until(s=>s.frame>before.frame+24,'Steering frames');await input(p,16,0);const after=await state();
    assert(Math.abs(after.players[p].x-before.players[p].x)>5,`Player ${p+1} did not move horizontally`);
    for(let q=0;q<players;q++)if(q!==p)assert(Math.abs(after.players[q].x-before.players[q].x)<Math.abs(after.players[p].x-before.players[p].x),`Player ${q+1} moved as much as the controlled player`);
    report.samples.push({label:`steer-${p+1}`,before,after});
    let seen=null;for(let attempt=0;attempt<6&&!seen;attempt++){await input(p,0,1);for(let n=0;n<6;n++){const s=await state();seen=s.shots.find(x=>x.status===1&&x.source===p&&(x.id===0||x.id===1));if(seen)break;await sleep(50);}await input(p,0,0);await sleep(150);}
    assert(seen,`No shot from player ${p+1} observed`);report.samples.push({label:`shot-${p+1}`,shot:seen});
    await until(s=>!s.shots.some(x=>x.id===3),'Previous bomb clears',30000);
    const bombs=(await state()).bombs;await tap(p,1);const afterBomb=(await state()).bombs;
    assert.equal(afterBomb[p],bombs[p]-1,`Player ${p+1} bomb supply`);for(let q=0;q<players;q++)if(q!==p)assert.equal(afterBomb[q],bombs[q],`Player ${q+1} bomb supply changed`);
    report.samples.push({label:`bomb-${p+1}`,before:bombs,after:afterBomb});
  }
  const final=await sample('flight-verified');assert.equal(final.hookError,0);assert(final.frame>active.frame);assert(final.updates>0,'Campaign hook did not update');
  if(final.graphics){assert(final.graphics[0]<0x3000&&final.graphics[1]<0x1000&&final.graphics[2]<0x200,'Graphics capacity exceeded');report.graphics_peak=final.graphics;}
  report.passed=true;console.log('PASS original campaign controller smoke');
} catch(error) {
  report.error=String(error);process.exitCode=1;console.error(error);
  if(state)try{report.last_state=await state();}catch{}
  if(call)try{const image=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,'failure.png'),Buffer.from(image.data,'base64'));}catch{}
} finally {
  await writeFile(join(output,'proof.json'),JSON.stringify(report,null,2)+'\n');await writeFile(join(output,'browser-log.json'),JSON.stringify(browserLog,null,2)+'\n');
  ws?.close();chrome?.kill();server.closeAllConnections();if(server.listening)await new Promise(r=>server.close(r));
}
