import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2);
const option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-reverse.z64'));
const output=resolve(option('--output','build/rom/reverse-campaign/venom-proof'));
const meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
assert(meta.campaign_symbols,'ROM metadata is missing campaign_symbols');
const symbols={...meta.symbols,...meta.campaign_symbols};
assert(meta.campaign.multilock && symbols.ML_State && symbols.ML_Layout, 'Missing reverse Multilock');
const address={game:0x80177834,nextGame:0x80161a32,lastGame:0x80161a34,play:0x80177854,
  frame:0x80177db0,level:0x80178234,player:0x80178280,mission:0x80177b48,
  missionPlanets:0x80177b90,missionStatus:0x80177930,cleared:0x800d3180,
  lives:0x80161aa0,totalHits:0x80161714,hits:0x80161a98,missionHits:0x80177b70,
  inputHold:symbols.gInputHold,weapon:symbols.ML_State,layout:symbols.ML_Layout,items:symbols.gItems,shots:symbols.gPlayerShots,
  playerNum:0x801778a0,mapInitialized:0x80177b40,map:0x801cd944,substate:0x801cd94c,
  previous:0x801cd950,current:0x801cd954,next:0x801cd958,choice:0x801cefdc,
  route:0x801ceecc,paths:0x801afd18,pathStatus:0x80177b50,magic:0x80720000,actors:0x80163fe0,levelPhase:0x8017827c,csFrame:0x80177a80,venom:symbols.gVenomMissionPhase,escapeLength:symbols.gVenomEscapeLength,escapeCount:symbols.gVenomEscapeObjectCount,path:0x80177d20,objectIndex:0x80177dc8};
// Use named symbols when supplied, while keeping the original ABI fallback explicit.
for(const [key,name] of Object.entries({map:'sMapState',previous:'sPrevPlanetId',current:'sCurrentPlanetId',next:'sNextPlanetId',paths:'sPaths'})){
  if(symbols[name])address[key]=symbols[name];
}
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),
  core:'parallel_n64',smoke_ram_writes:false,scenario_setup_writes:[],samples:[],hardware_verified:false,passed:false,
  scope:'Natural controller boot, cloud opening and rival arrival. Disclosed damage fixtures exercise native rival defeat and departure; state-carry marker and reverse course endpoint acceleration are disclosed. Not an unaided combat or full reversed-course playthrough.'};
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
        h=p=>d.getUint16((p&0x1fffffff)^2,true),b=p=>d.getUint8((p&0x1fffffff)^3),f=p=>d.getFloat32(p&0x1fffffff,true);
      const p=w(a.player)&0x1fffffff,valid=p>0&&p<0x400000;
      const field=i=>w(a.layout+4*i), capacity=w(a.weapon+4),count=w(a.weapon+8);
      const marks=Array.from({length:Math.min(count,3)},(_,i)=>w(a.weapon+field(13)+i*field(14)+4));
      const pickups=Array.from({length:20},(_,i)=>i).filter(i=>b(a.items+i*0x6c)&&h(a.items+i*0x6c+2)===327&&b(a.weapon+field(12)+i));
      const volleyTargets=Array.from({length:15},(_,i)=>i).filter(i=>b(a.shots+i*0x70)===1&&h(a.shots+i*0x70+2)===8&&w(a.weapon+field(11)+i*field(15)+12))
        .map(i=>w(a.weapon+field(11)+i*field(15)+4));
      return {multilock:{capacity,marks,pickups,volleyTargets,buttons:h(w(a.inputHold)),volleys:w(a.weapon+field(6)),bombs:w(0x80177da0)},mem:w(0x318),magic:w(a.magic),game:w(a.game),nextGame:h(a.nextGame),lastGame:h(a.lastGame),
        play:w(a.play),frame:w(a.frame),level:w(a.level),player:p,playerState:valid?w(p+0x1c8):null,
        hookError:w(a.magic+12),venom:w(a.venom),levelPhase:w(a.levelPhase),csFrame:w(a.csFrame),
        path:f(a.path),escapeLength:f(a.escapeLength),escapeCount:w(a.escapeCount),objectIndex:w(a.objectIndex),
        shields:valid?signed(p+0x264):null,gold:b(0x80161a90),hits:w(a.hits),laser:w(0x80161aa8),
        wings:valid?[b(p+0x49c),b(p+0x49d)]:[],wingHealth:[w(0x80177d10),w(0x80177d28)],
        savedShields:w(0x80177c9c),savedHits:w(0x80177ca4),
        rivals:[4,5,6,7].map(i=>{const q=a.actors+i*0x2f4;return {index:i,status:b(q),health:d.getInt16(((q+0xce)&0x1fffffff)^2,true),state:h(q+0xb8),ai:h(q+0xe4),damage:h(q+0xd6),dmgType:b(q+0xd0)};}),
        alive:[0,1,2,3].map(i=>w(0x80177cd0+i*4)),followers:[57,58,59].map(i=>b(a.actors+i*0x2f4)),
        mission:w(a.mission),missionPlanets:Array.from({length:7},(_,i)=>signed(a.missionPlanets+i*4)),
        outcome:b(a.missionStatus),mapInitialized:w(a.mapInitialized),map:w(a.map),substate:w(a.substate),
        previous:signed(a.previous),current:signed(a.current),next:signed(a.next),route:w(a.route),choice:w(a.choice),lives:signed(a.lives),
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
  assert.equal(start.mem,0x800000,'Expansion Pak RAM was not enabled');
  assert.equal(start.level,19,'New campaign must start at Venom 2');
  assert.equal(start.current,13,'New campaign map must select Venom');
  assert.equal(start.mission,0);assert.equal(start.missionPlanets[0],13);
  report.map_boot=start;await shot('reverse-map-venom');
  console.log('PASS natural reverse map boot');

  const launchDeadline=Date.now()+300000;let active;const seenPhases=new Set();
  while(Date.now()<launchDeadline){
    active=await state();
    if(active.game===7 && active.play===2 && active.csFrame>5 && !seenPhases.has(active.venom)){
      seenPhases.add(active.venom);report.samples.push({label:'natural-phase-'+active.venom,...active});
      await shot('natural-phase-'+active.venom);
    }
    if(active.game===7&&active.level===19&&active.play===2&&active.playerState===3)break;
    if(active.game===7)assert.equal(active.level,19,'Campaign launched the wrong mission');
    if(Date.now()-lastControl>1200){
      if(active.game===4)await tap(active.map===0?3:0);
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

  assert(seenPhases.has(0),'Natural cloud opening was not observed');
  assert(seenPhases.has(1),'Natural arrival was not observed');
  assert.equal(active.venom,2,'Active flight must be native rival battle');
  assert(active.rivals.every(r=>r.status===2&&r.ai===r.index&&r.health>0),'Four native rival actors must be alive');
  const fixture=async(kind,writes,body)=>{
    report.scenario_setup_writes.push({kind,writes});
    await evaluate(`(()=>{const d=reverseView(),a=reverseAddress,
      w=(p,v)=>d.setInt32(p&0x1fffffff,v,true),h=(p,v)=>d.setUint16((p&0x1fffffff)^2,v,true),
      b=(p,v)=>d.setUint8((p&0x1fffffff)^3,v),f=(p,v)=>d.setFloat32(p&0x1fffffff,v,true),
      r=p=>d.getUint32(p&0x1fffffff,true),p=r(a.player)&0x1fffffff;${body}})()`);
  };
  const sample=async label=>{const s=await state();assert.equal(s.hookError,0);report.samples.push({label,...s});await shot(label);return s;};
  // Exercise the installed cartridge entries and actual rivals. Only the drop and aim are staged.
  assert.equal(active.multilock.capacity,1);
  const rival=a=>address.actors+a*0x2f4;
  const dropper=rival(7);
  const restore=await evaluate("(()=>{const d=reverseView(),q="+(dropper&0x1fffffff)+";return [d.getUint32(q+0x24,true),d.getUint8((q+0x44)^3)]})()");
  await fixture('eligible enemy laser drop',['temporarily give the last rival a laser drop and call the retail enemy-drop entry','equip hyper lasers'],
    `w(0x80161aa8,2);b(${dropper}+0x44,9);w(${dropper}+0x24,0x800660f0);`);
  const dropped=await until(s=>s.multilock.pickups.length,'Enemy laser drop did not produce an M');
  await fixture('collect enemy M',['restore rival action and drop table','mark the spawned M as collected by player zero'],
    `w(${dropper}+0x24,${restore[0]});b(${dropper}+0x44,${restore[1]});
     const item=a.items+${dropped.multilock.pickups[0]}*0x6c;b(item+0x4c,1);h(item+0x4e,0);`);
  const upgraded=await until(s=>s.multilock.capacity===2,'M pickup did not unlock a second shot');
  assert.equal(upgraded.multilock.bombs,active.multilock.bombs);
  // Pause evasive maneuvers while checking the weapon. Keep both retail actors and their target flags.
  await fixture('hold rivals in firing range',['temporarily pause rival 4 and 5 AI and space them inside the current camera view'],
    `window.rivalActions=[4,5].map((n,i)=>{
       const t=a.actors+n*0x2f4,action=r(t+0x24),pos=k=>d.getFloat32(p+k,true);
       const dx=pos(0x4c)-pos(0x40),dy=pos(0x50)-pos(0x44),dz=pos(0x54)-pos(0x48);
       const depth=5500/Math.hypot(dx,dy,dz),side=(i===0?-650:650)/Math.hypot(dx,dz);
       w(t+0x24,0);f(t+4,pos(0x40)+dx*depth+dz*side);
       f(t+8,pos(0x44)+dy*depth);f(t+12,pos(0x48)+dz*depth-dx*side);
       for(let k=0;k<3;k++)f(t+0xe8+4*k,0);return action;
     });`);
  await input(0,1);
  await until(s=>(s.multilock.buttons & 0x8000) && s.frame>=upgraded.frame+4,'A press did not settle before aiming');
  for(const index of [4,5]){
    await fixture('aim at rival '+index,['position a player search projectile at the live rival; the game acquires the lock'],
      `const q=a.shots+12*0x70,t=${rival(index)};new Uint8Array(d.buffer,d.byteOffset+(q&0x1fffffff),0x70).fill(0);
       b(q,1);h(q+2,4);w(q+0x1c,12);w(q+0x64,30);
       const pos=offset=>d.getFloat32((t+offset)&0x1fffffff,true);
       f(q+4,pos(4));f(q+8,pos(8)+pos(0x38));f(q+12,pos(12));`);
    await until(s=>s.multilock.marks.includes(index),'Rival '+index+' did not lock');
  }
  await sample('two-rival-locks');
  await input(0,0);
  await until(s=>!(s.multilock.buttons & 0x8000),'A release did not reach the game');
  await input(0,1);
  const fired=await until(s=>s.multilock.volleys>upgraded.multilock.volleys,'A did not fire a Multilock volley');
  await input(0,0);
  assert.deepEqual(fired.multilock.volleyTargets,[4,5]);
  assert.deepEqual(fired.multilock.marks,[]);
  await fixture('resume rival AI',['restore the original rival update callbacks'],
    'rivalActions.forEach((action,i)=>w(a.actors+(4+i)*0x2f4+0x24,action));');
  report.multilock_volley=fired.multilock;
  console.log('PASS spawned M pickup and two-target volley against Venom rivals');

  await fixture('nonlethal explosion damage',[
    'player mercyTimer=30000 (keep test observation alive)',
    'Fox rival health=100, dmgType=DMG_EXPLOSION, damage=500, source=player',
    'Fox rival barrel-roll defenses cleared for deterministic damage acceptance'],
    `w(p+0x498,30000);const q=a.actors+4*0x2f4;h(q+0xce,100);b(q+0xd0,2);h(q+0xd6,500);h(q+0xd4,1);
     f(q+0x114+22*4,0);f(q+0x114+23*4,0);h(q+0xc6,0);`);
  const bomb=await until(s=>s.rivals[0].dmgType===0&&s.rivals[0].health<100,'Native rivals did not accept bomb damage');
  assert.equal(bomb.rivals[0].health,90,'Native bomb damage cap must be ten HP, not invulnerability');
  report.bomb_damage=bomb;await sample('bomb-damage-cap');
  for(let i=0;i<4;i++){
    await fixture('lethal beam damage',[
      'rival '+i+' dmgType=DMG_BEAM, damage=1000, source=player',
      'rival barrel-roll defenses cleared for deterministic damage acceptance'],
      `const q=a.actors+${i+4}*0x2f4;b(q+0xd0,1);h(q+0xd6,1000);h(q+0xd4,1);
       f(q+0x114+22*4,0);f(q+0x114+23*4,0);h(q+0xc6,0);`);
    await until(s=>s.alive[i]===0,'Rival '+i+' did not enter native defeated state');
    await sample('rival-defeated-'+i);
  }
  const departure=await until(s=>s.venom===3&&s.playerState===7,'Four defeats did not start native departure',60000);
  report.departure=departure;
  await fixture('state-carry marker',[
    'player shields=173, gold rings=2, hitCount=47, laser=1',
    'right/left wing state=1/2, right/left wing health=21/37'],
    'w(p+0x264,173);b(0x80161a90,2);w(a.hits,47);w(0x80161aa8,1);b(p+0x49c,1);b(p+0x49d,2);w(0x80177d10,21);w(0x80177d28,37);');
  // The escape loader carries the lasers in. Player_Shoot then downgrades them for the broken wing.
  const temple=meta.venom_escape==='temple';
  const waterfall=!temple && args.includes('--waterfall');
  const escapeLevel=temple?6:0;
  const escapeEntry=await until(s=>s.level===escapeLevel && s.venom===4 && s.laser===1,
    'Twin lasers did not carry into the Venom escape loader',90000);
  report.escape_entry_laser=escapeEntry.laser;
  const escape=await until(s=>s.game===7&&s.level===escapeLevel&&s.levelPhase===2&&s.play===2&&s.playerState===3&&
    (temple?s.escapeCount>100&&s.escapeLength>100000:s.path>=42500&&s.objectIndex>0),'Native departure did not enter '+meta.venom_escape,90000);
  assert.equal(escape.multilock.capacity,2);assert.deepEqual(escape.multilock.marks,[]);
  assert.equal(escape.venom,4);assert.equal(escape.shields,173);assert.equal(escape.gold,2);assert.equal(escape.hits,47);
  assert.deepEqual(escape.wings,[1,2]);assert.deepEqual(escape.wingHealth,[21,37]);
  if(!temple)assert(escape.path<46000,'City entry must skip the offshore approach');
  report.escape=escape;await sample(temple?'reversed-venom-one':'venom-city');
  const flight=await until(s=>s.path>escape.path+1000&&s.objectIndex>escape.objectIndex,'Reversed scenery loading or outward flight stalled',60000);
  assert.equal(flight.laser,0,'Broken wing must restore single lasers during active flight');
  if(temple){
    assert.equal(escape.escapeCount,meta.venom_course.reversed_records);
    assert(escape.escapeLength>600000,'Full reversed Venom course is missing');
    await fixture('Golemech defeat; the reversed course continues', ['Boss dying timer expires without ending the mission'], 'b(0x8016f110,3);h(0x8016f110+0x52,0);');
    await sample('venom-course-scenery');
    await fixture('reverse course endpoint acceleration',[
      'gPathProgress and player zPath moved to escapeLength-2000',
      'player z/trueZ aligned with outward path, mercyTimer=30000'],
      'const length=d.getFloat32(a.escapeLength&0x1fffffff,true);f(a.path,length-2000);f(p+0x144,length-2000);f(p+0x7c,-length+2000);f(p+0x138,-length+2000);w(p+0x498,30000);');
  }else{
    await sample('venom-city-running');
    await fixture(waterfall?'City waterfall outcome':'City standard outcome',
      ['Player NEXT, fadeout type 4',waterfall?'MISSION_ACCOMPLISHED':'MISSION_COMPLETE'],
      `w(p+0x1c8,6);w(p+0x1f8,0);w(0x8017837c,4);b(a.missionStatus,${waterfall?1:0});`);
  }
  const finish=await until(s=>s.game===4&&s.mapInitialized===2&&s.mission===1,'Escape endpoint did not complete through native map transition',90000);
  assert.equal(finish.previous,13);assert.equal(finish.next,temple||waterfall?2:1,'Wrong map exit after Venom');
  report.completed=finish;await sample('venom-completed-map');
  report.core_settings=await evaluate('EJS_emulator.getCoreSettings()');
  report.passed=true;
  console.log('PASS Venom cartridge cloud opening, rival damage/defeat, state carry, escape and map return (disclosed fixtures)');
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
