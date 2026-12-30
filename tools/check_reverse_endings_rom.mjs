import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2);
const option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-reverse.z64'));
const output=resolve(option('--output','build/rom/reverse-campaign/endings'));
const phase='completion-transitions';
const meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
assert(meta.campaign_symbols,'ROM metadata is missing campaign_symbols');
const planetNames=['METEO','AREA_6','BOLSE','SECTOR_Z','SECTOR_X','SECTOR_Y','KATINA','MACBETH','ZONESS','CORNERIA','TITANIA','AQUAS','FORTUNA','VENOM','SOLAR'];
const planetId=Object.fromEntries(planetNames.map((name,i)=>['PLANET_'+name,i]));
const levels=[1,3,17,18,2,5,16,11,8,0,12,13,14,19,7];
const pathTypes={PL_PATH_BLU:0,PL_PATH_YLW:1,PL_PATH_RED:2,PL_WARP_YLW:3,PL_WARP_RED:4};
const source=await readFile(new URL('../src/overlays/ovl_menu/fox_map.c',import.meta.url),'utf8');
const table=source.match(/PlanetPath sPaths\[24\] = \{([\s\S]*?)\n\};/);
assert(table,'Native reverse route table was not found');
const routes=[...table[1].matchAll(/\{\s*(PL_\w+),\s*(PLANET_\w+),\s*(PLANET_\w+),\s*(\d+),/g)]
  .map(([,kind,end,start,length],index)=>({index,type:pathTypes[kind],start:planetId[start],end:planetId[end],length:Number(length)}));
assert.equal(routes.length,24);
const paths=[];
function walk(path){
  const exits=routes.filter(r=>r.start===path.at(-1));
  if(!exits.length){assert.equal(path.at(-1),9,'Native route has a non-Corneria dead end');paths.push(path);return;}
  for(const exit of exits){assert(!path.includes(exit.end),'Native route cycle');walk([...path,exit.end]);}
}
walk([13]);assert.equal(paths.length,25);assert(paths.every(p=>p.length===7));
const symbols={...meta.symbols,...meta.campaign_symbols};
const address={game:0x80177834,nextGame:0x80161a32,lastGame:0x80161a34,play:0x80177854,
  frame:0x80177db0,level:0x80178234,player:0x80178280,mission:0x80177b48,
  missionPlanets:0x80177b90,missionStatus:0x80177930,cleared:0x800d3180,
  lives:0x80161aa0,totalHits:0x80161714,hits:0x80161a98,missionHits:0x80177b70,
  playerNum:0x801778a0,mapInitialized:0x80177b40,map:0x801cd944,substate:0x801cd94c,
  previous:0x801cd950,current:0x801cd954,next:0x801cd958,choice:0x801cefdc,
  route:0x801ceecc,paths:0x801afd18,pathStatus:0x80177b50,magic:0x80720000,
  nextLevel:0x80161a30,nextPhase:0x80161a2e,csFrame:0x80177a80,fade:0x8017837c,
  alpha:0x80178340,alphaTarget:0x80178358,alphaStep:0x8017835c};
// Use named symbols when supplied, while keeping the original ABI fallback explicit.
for(const [key,name] of Object.entries({map:'sMapState',previous:'sPrevPlanetId',current:'sCurrentPlanetId',next:'sNextPlanetId',paths:'sPaths'})){
  if(symbols[name])address[key]=symbols[name];
}
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),
  core:'parallel_n64',phase,smoke_ram_writes:false,scenario_setup_writes:[],
  native_route_paths:paths.length,samples:[],hardware_verified:false,passed:false};
await mkdir(output,{recursive:true});
const {server,url}=await startBolseServer({rom,campaign:'reverse'});
const profile=await mkdtemp(join(output,'chrome-'));
const chrome=spawn('/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage',
  '--use-angle=swiftshader','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required',
  '--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ws,evaluate,call,state;
const browserLog=[];
try{
  let port;
  for(let i=0;i<100;i++){try{port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break;}catch{}await sleep(100);}
  assert(port,'Chromium did not start');
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((yes,no)=>{ws.onopen=yes;ws.onerror=no;});
  let sequence=0;const pending=new Map();
  ws.onmessage=e=>{
    const m=JSON.parse(e.data),p=pending.get(m.id);
    if(m.method==='Runtime.exceptionThrown'||m.method==='Log.entryAdded')browserLog.push(m);
    if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);
  };
  call=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method));},30000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});
  evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;};
  await call('Runtime.enable');await call('Page.enable');await call('Log.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:940,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url});
  let ready=false;
  for(let i=0;i<180;i++){try{ready=await evaluate('!!(window.EJS_emulator?.started&&EJS_emulator.gameManager?.Module?.HEAPU8&&window.findRadioRam)');}catch{}if(ready)break;await sleep(500);}
  assert(ready,'N64 emulator did not boot');
  let located=false;
  for(let i=0;i<100;i++){
    located=await evaluate(`(()=>{const h=EJS_emulator.gameManager.Module.HEAPU8,b=findRadioRam(h);if(b===null)return false;window.reverseRam=b;return true;})()`);
    if(located)break;await sleep(100);
  }
  assert(located,'Original engine RDRAM signature was not found');
  await evaluate(`(()=>{
    window.reverseAddress=${JSON.stringify(address)};
    window.reverseView=()=>new DataView(EJS_emulator.gameManager.Module.HEAPU8.buffer,reverseRam);
    window.reverseState=()=>{
      const d=reverseView(),a=reverseAddress,w=p=>d.getUint32(p&0x1fffffff,true),signed=p=>d.getInt32(p&0x1fffffff,true),
        h=p=>d.getUint16((p&0x1fffffff)^2,true),b=p=>d.getUint8((p&0x1fffffff)^3);
      const p=w(a.player)&0x1fffffff,valid=p>0&&p<0x400000;
      return {mem:w(0x318),magic:w(a.magic),boots:w(a.magic+4),hookError:w(a.magic+12),game:w(a.game),nextGame:h(a.nextGame),lastGame:h(a.lastGame),
        play:w(a.play),frame:w(a.frame),level:w(a.level),player:p,playerState:valid?w(p+0x1c8):null,
        csState:valid?w(p+0x1d0):null,csTimer:valid?w(p+0x1f8):null,csFrame:w(a.csFrame),alpha:w(a.alpha),fade:w(a.fade),
        mission:w(a.mission),missionPlanets:Array.from({length:7},(_,i)=>signed(a.missionPlanets+i*4)),
        outcome:b(a.missionStatus),mapInitialized:w(a.mapInitialized),map:w(a.map),substate:w(a.substate),
        previous:signed(a.previous),current:signed(a.current),next:signed(a.next),route:w(a.route),choice:w(a.choice),lives:d.getInt16((a.lives&0x1fffffff)^2,true),
        routes:Array.from({length:24},(_,i)=>{const p=a.paths+i*28;return {index:i,type:w(p),start:w(p+4),end:w(p+8),length:w(p+12)};})};
    };
  })()`);
  state=()=>evaluate('reverseState()');
  const shot=async name=>{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,name+'.png'),Buffer.from(s.data,'base64'));};
  const input=(button,value)=>evaluate(`EJS_emulator.gameManager.simulateInput(0,${button},${value})`);
  const tap=async(button,ms=120)=>{await input(button,button>=16?32767:1);await sleep(ms);await input(button,0);await sleep(180);};
  const until=async(predicate,label,ms=30000)=>{const end=Date.now()+ms;let s;while(Date.now()<end){s=await state();if(predicate(s))return s;await sleep(100);}throw Error(label+': '+JSON.stringify(s));};

  // This first phase only observes RAM and sends ordinary controller inputs.
  let start,lastControl=0;const startDeadline=Date.now()+180000;
  while(Date.now()<startDeadline){
    start=await state();
    if(start.game===4&&start.magic===0x52565253&&start.mapInitialized===2)break;
    if(start.game===7&&start.level===17)throw Error('Standalone Bolse auto-start is still enabled');
    if(Date.now()-lastControl>900){
      if(start.game===2)await tap(3);
      else if(start.game===3)await tap(0);
      lastControl=Date.now();
    }
    await sleep(100);
  }
  assert.equal(start.game,4,'Controller input did not reach the campaign map');
  assert.equal(start.magic,0x52565253,'Reverse module did not initialize');
  assert.equal(start.hookError,0,'Campaign hook installation failed');
  assert(start.boots>0,'Campaign bootstrap did not complete');
  assert.equal(start.mem,0x800000,'Expansion Pak RAM was not enabled');
  assert.equal(start.level,19,'New campaign must start at Venom 2');
  assert.equal(start.current,13,'New campaign map must select Venom');
  assert.equal(start.mission,0);assert.equal(start.missionPlanets[0],13);
  assert.deepEqual(start.routes,routes,'Cartridge map differs from the native reverse graph');
  report.map_boot=start;await shot('reverse-map-venom');
  console.log('PASS natural reverse map boot and all 24 native route records');

  const launchDeadline=Date.now()+180000;let active;
  while(Date.now()<launchDeadline){
    active=await state();
    if(active.game===7&&active.level===19&&active.play===2&&active.playerState===3)break;
    if(active.game===7)assert.equal(active.level,19,'Campaign launched the wrong mission');
    if(Date.now()-lastControl>1200){
      if(active.game===4)await tap(active.map===0?3:0);
      else if(active.game===7)await tap(3);
      lastControl=Date.now();
    }
    await sleep(100);
  }
  assert.equal(active.game,7);assert.equal(active.level,19);assert.equal(active.play,2);
  assert.equal(active.playerState,3,'Venom did not reach active flight');
  report.venom_active=active;await shot('venom-active');
  await until(s=>s.game===7&&s.level===19&&s.frame>=active.frame+45,'Venom frame progression stalled',30000);
  report.read_only_smoke_passed=true;
  console.log('PASS natural Venom launch and active frame progression');

  // Fixtures enter real missions through the engine's normal scene-loading path.
  // Completion fixtures alter only player/cutscene state. They never write a
  // destination state: the original engine and campaign hooks must produce it.
  async function fixture(label,writes){
    report.scenario_setup_writes.push({label,writes});
    await evaluate(`(()=>{const d=reverseView();for(const x of ${JSON.stringify(writes)}){
      const p=x.address&0x1fffffff;
      if(x.size===1)d.setUint8(p^3,x.value);
      else if(x.size===2)d.setUint16(p^2,x.value,true);
      else d.setInt32(p,x.value,true);
    }})()`);
  }
  const word=(name,address,value)=>({name,address,value,size:4});
  const half=(name,address,value)=>({name,address,value,size:2});
  const byte=(name,address,value)=>({name,address,value,size:1});
  async function enterMission(planet){
    const level=levels[planet];
    await fixture('mission-entry-'+planetNames[planet],[
      ...Array.from({length:4},(_,i)=>byte('stop player noise '+i,0x8014b8bc+i*0x70,255)),
      word('missionNumber',address.mission,0),word('hitCount',address.hits,37),
      word('totalHits',address.totalHits,0),half('lifeCount[0]',address.lives,3),
      byte('missionStatus',address.missionStatus,0),
      ...Array.from({length:7},(_,i)=>word('missionPlanet['+i+']',address.missionPlanets+i*4,i===0?planet:-1)),
      half('nextLevelPhase',address.nextPhase,0),half('nextLevel',address.nextLevel,level),
      half('lastGameState',address.lastGame,4),half('nextGameState',address.nextGame,7),
    ]);
    let observed,lastTap=0;const deadline=Date.now()+120000;
    while(Date.now()<deadline){
      observed=await state();
      if(observed.game===7&&observed.level===level&&observed.play===2&&observed.playerState===3)break;
      if(observed.game===7&&observed.level===level&&Date.now()-lastTap>1200){await tap(3);lastTap=Date.now();}
      await sleep(100);
    }
    assert.equal(observed.game,7);assert.equal(observed.level,level);
    assert.equal(observed.play,2);assert.equal(observed.playerState,3,'Mission entry never reached active play');
    assert.equal(observed.hookError,0);
    await shot('entry-'+planetNames[planet].toLowerCase());
    return observed;
  }
  async function expectMap(planet,outcome,label){
    const exits=routes.filter(r=>r.start===planet);
    const expected=exits[outcome===1&&exits.length>1?1:0].end;
    const result=await until(s=>s.game===4&&s.nextGame===0&&s.mapInitialized===2&&s.mission===1&&s.previous===planet,
      label+' did not return through the campaign map',60000);
    assert.equal(result.next,expected,label+' selected the wrong reverse route');
    assert.equal(result.hookError,0);assert.deepEqual(result.routes,routes);
    report.transitions.push({label,expected:planetNames[expected],state:result});
    await shot(label);console.log('PASS '+label+' -> '+planetNames[expected]);
  }
  report.transitions=[];
  // Use the real level loader and actor dispatch table. Only advance the
  // approach and flip timers, leaving the HP, HUD and shots to the cartridge.
  let entered=await enterMission(0);
  const syms=meta.campaign_symbols;
  const float=(name,addr,n)=>word(name,addr,new Int32Array(new Float32Array([n]).buffer)[0]);
  const boss=syms.gBosses;
  const crusher=()=>evaluate(`(()=>{
    const d=reverseView(),b=${boss},w=p=>d.getUint32(p&0x1fffffff,true),
      h=p=>d.getUint16((p&0x1fffffff)^2,true);
    let lasers=0;
    for(let i=0;i<100;i++){
      const e=${syms.gEffects}+i*0x8c;
      if(d.getUint8((e&0x1fffffff)^3)&&h(e+2)===353&&w(e+0x1c)===${syms.Crusher_DrawLaser}) lasers++;
    }
    return {id:h(b+2),state:h(b+0x4e),hp:Array.from({length:7},(_,i)=>h(b+0x8c+i*2)),
            frame:w(${syms.gBossFrameCount}),bar:w(${syms.gBossHealthBar}),lasers};
  })()`);
  await fixture('Meteo approach to Crusher spawn record 872',[
    word('load objects',syms.gLoadLevelObjects,1),word('object index',syms.gObjectLoadIndex,872),
    float('path',syms.gPathProgress,302100),float('player zPath',entered.player+0x144,302100),
    float('player pos.z',entered.player+0x7c,-302100),float('player trueZ',entered.player+0x138,-302100),
    word('mercy',entered.player+0x498,30000),
  ]);
  await until(s=>s.frame>entered.frame+24,'Crusher spawn');
  const initial=await crusher();
  report.crusher={initial};
  assert.equal(initial.id,297);
  assert.deepEqual(initial.hp,[80,80,80,80,300,360,360]);
  await fixture('Crusher flip to exposed rear turrets',[
    half('state',boss+0x4e,9),half('timer',boss+0x50,90),
    float('flip',boss+0x10,-180),float('boss depth',boss+12,-306000),
    word('boss clock',syms.gBossFrameCount,419),
  ]);
  let fired;
  for(let i=0;i<120;i++){
    fired=await crusher();
    if(fired.lasers>0)break;
    await sleep(80);
  }
  report.crusher.fired=fired;
  assert.equal(fired.bar,255);
  assert(fired.lasers>0,'Crusher did not emit blue turret lasers');
  await shot('meteo-crusher');
  console.log('PASS reverse Meteo Crusher health, HUD and blue turret fire');

  entered=await enterMission(1);
  await fixture('Area6 original completion, final case 3 fade',[
    word('player.state LEVEL_COMPLETE',entered.player+0x1c8,7),
    word('player.csState',entered.player+0x1d0,3),word('player.csTimer',entered.player+0x1f8,0),
    word('cutsceneFrame',address.csFrame,1090),word('fillAlpha',address.alpha,255),
    word('fillAlphaTarget',address.alphaTarget,255),word('fillAlphaStep',address.alphaStep,8),
    byte('missionStatus COMPLETE',address.missionStatus,0),
  ]);
  await expectMap(1,0,'area6-original-completion');

  entered=await enterMission(2);
  await fixture('Bolse docking completion entry',[
    word('player.state LEVEL_COMPLETE',entered.player+0x1c8,7),
    word('player.csState',entered.player+0x1d0,0),word('player.csTimer',entered.player+0x1f8,0),
  ]);
  const docking=await until(s=>s.game===7&&s.level===17&&s.playerState===7&&s.csState===1&&s.csTimer>0,
    'Real Bolse docking completion did not initialize');
  assert.equal(docking.outcome,1,'Docking must set MISSION_ACCOMPLISHED');
  report.bolse_docking_initialized=docking;await shot('bolse-docking-initialized');
  await fixture('Bolse docking final timer/fade',[
    word('player.csTimer',docking.player+0x1f8,0),word('fillAlpha',address.alpha,255),
    word('fillAlphaTarget',address.alphaTarget,255),
  ]);
  await expectMap(2,1,'bolse-docking-completion');

  entered=await enterMission(9);
  await fixture('Corneria original NEXT completion fade',[
    word('player.state NEXT',entered.player+0x1c8,6),
    word('player.csTimer',entered.player+0x1f8,0),word('fadeoutType',address.fade,4),
    word('fillAlpha',address.alpha,255),word('fillAlphaTarget',address.alphaTarget,255),
  ]);
  const ending=await until(s=>s.game===8&&s.nextGame===0,'Corneria did not enter the ending',60000);
  assert.equal(ending.hookError,0);assert.equal(ending.level,0);
  report.transitions.push({label:'corneria-ending',state:ending});
  const credits=await until(s=>s.game===8&&s.level===0xffffffff,'Ending initialization did not finish',30000);
  await until(s=>s.game===8&&s.csFrame>=credits.csFrame+45,'Ending cutscene progression stalled',30000);
  await shot('corneria-ending');console.log('PASS Corneria original NEXT -> ending');
  report.completion_fixtures_passed=true;
  report.core_settings=await evaluate('EJS_emulator.getCoreSettings()');
  report.passed=true;
  console.log('PASS reversed N64 campaign '+phase+' verification');
}catch(error){
  report.error=String(error);process.exitCode=1;console.error(error);
  if(state)try{report.last_state=await state();}catch{}
  if(evaluate)try{report.fault=await evaluate(`(()=>{const d=reverseView(),w=a=>d.getUint32(a&0x1fffffff,true),t=w(0xc7eb4);return {thread:t,context:t?Array.from({length:80},(_,i)=>w(t+0x20+i*4)):[]};})()`);}catch{}
  if(call)try{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,'failure.png'),Buffer.from(s.data,'base64'));}catch{}
}finally{
  await writeFile(join(output,'browser-log.json'),JSON.stringify(browserLog,null,2)+'\n');
  await writeFile(join(output,'proof.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();chrome.kill();await new Promise(r=>server.close(r));
}
