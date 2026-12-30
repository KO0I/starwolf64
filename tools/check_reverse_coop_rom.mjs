import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2);
const option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-reverse.z64'));
const output=resolve(option('--output','build/rom/reverse-coop'));
assert([2,3,4].includes(Number(option('--players','2'))),'--players must be 2, 3, or 4');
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
  route:0x801ceecc,paths:0x801afd18,pathStatus:0x80177b50,magic:0x80720000};
// Use named symbols when supplied, while keeping the original ABI fallback explicit.
for(const [key,name] of Object.entries({map:'sMapState',previous:'sPrevPlanetId',current:'sCurrentPlanetId',next:'sNextPlanetId',paths:'sPaths'})){
  if(symbols[name])address[key]=symbols[name];
}
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),
  core:'parallel_n64',smoke_ram_writes:false,scenario_setup_writes:[],
  native_route_paths:paths.length,samples:[],hardware_verified:false,passed:false,scope:'Controller-only launch, movement, weapons and bomb supply; deep mode uses disclosed knockout, boss-defeat, controller-connection, course-position and stage-completion fixtures.'};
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



  await evaluate(`(()=>{
    window.coopSymbols=${JSON.stringify(symbols)};
    window.reverseState=()=>{
      const d=reverseView(),w=p=>d.getUint32(p&0x1fffffff,true),f=p=>d.getFloat32(p&0x1fffffff,true),b=p=>d.getUint8((p&0x1fffffff)^3),p=w(0x80178280)&0x1fffffff;
      return {game:w(0x80177834),play:w(0x80177854),frame:w(0x80177db0),level:w(0x80178234),versus:w(0x801778e8),cams:w(0x801778a8),menu:w(0x801b9124),menuState:w(0x801b912c),map:w(0x801cd944),mapSub:w(0x801cd94c),mapTimer:w(coopSymbols.sMapTimer3),medal:w(0x801cd98c),played:w(0x801cd980),mapInitialized:w(0x80177b40),mission:w(0x80177b48),next:w(0x801cd958),statusTimer:w(0x80177838),viewScale:f(0x80161a14),mode:w(0x80177880),path:f(0x80177d20),boss:b(0x8016f110),ground:b(0x80177a98),backdrop:b(0x80177ab0),loadIndex:w(0x80177dc8),bombs:Array.from({length:4},(_,i)=>w(0x80177da0+i*4)),actors:Array.from({length:60},(_,i)=>{const q=0x80163fe0+i*0x2f4;return {status:b(q),id:d.getUint16(((q+2)&0x1fffffff)^2,true)};}).filter(a=>a.status),graphics:Array.from({length:3},(_,i)=>w(coopSymbols.gCoopGraphicsUsage+i*4)),markers:Array.from({length:4},(_,i)=>w(coopSymbols.gCoopMarkerMask+i*4)),hookError:w(0x8072000c),coop:w(coopSymbols.gCoopPlayers),phase:w(coopSymbols.gVenomMissionPhase),
        plugged:Array.from({length:4},(_,i)=>b(0x800dd8b0+i)),
        players:p>0&&p<0x800000?Array.from({length:4},(_,i)=>{const q=p+i*0x4e0;return {num:w(q+0x1c4),state:w(q+0x1c8),x:f(q+0x74),y:f(q+0x78),z:f(q+0x7c),roll:f(q+0xec),shields:w(q+0x264),trueZ:f(q+0x138),boost:f(q+0x110),pathX:f(q+0xac),pathTarget:f(q+0xb8),yaw:f(q+0xe8)+f(q+0x114),form:w(q+0x1cc),draw:w(q+0x234),camera:Array.from({length:6},(_,k)=>f(q+0x40+k*4))};}):[]};
    };
  })()`);
  const sample=async label=>{const s=await state();report.samples.push({label,...s});console.log(label,JSON.stringify({game:s.game,level:s.level,frame:s.frame,coop:s.coop,map:s.map,mapSub:s.mapSub,medal:s.medal,path:s.path,bombs:s.bombs,graphics:s.graphics,shields:s.players.map(p=>p.shields)}));await shot(label);return s;};
  const inputPort=(p,b,v)=>evaluate(`EJS_emulator.gameManager.simulateInput(${p},${b},${v})`);
  const portTap=async(p,b)=>{await inputPort(p,b,b>=16?32767:1);await sleep(180);await inputPort(p,b,0);await sleep(700);};
  for(let i=0;i<50;i++){const s=await state();if(s.game===3)break;if(s.game===2)await tap(3);await sleep(750);}
  await until(s=>s.game===3,'Main menu');await sleep(3000);await sample('main-menu');
  await portTap(0,18);await portTap(0,18);await portTap(0,0);await sleep(2500);
  await sample('versus-menu');
  if(args.includes('--versus')) {
    await portTap(0,0);
    const deadline=Date.now()+180000;
    while(Date.now()<deadline){const s=await state();if(s.game===7&&s.play===2)break;for(let p=0;p<4;p++)await portTap(p,0);}
    const versus=await sample('ordinary-versus');assert.equal(versus.versus,1);assert.equal(versus.level,20);assert.equal(versus.coop,0);assert.equal(versus.cams,4);
    await until(s=>s.frame>versus.frame+100,'Versus simulation');await sample('ordinary-versus-running');
  } else {
  for(let i=0;i<3;i++)await portTap(0,18);
  await portTap(0,0);await sample('coop-lobby');
  for(let n=2;n<Number(option('--players','2'));n++)await portTap(0,16);
  await portTap(0,0);
  await until(s=>s.game===4&&s.mapInitialized===2&&s.coop===Number(option('--players','2')),'Co-op map',60000);await sample('coop-map');
  if(args.includes('--stage')) {
    const level=Number(option('--stage','17')),planet=levels.indexOf(level);
    report.scenario_setup_writes.push({kind:'Focused stage launch',level,planet});
    await evaluate(`(()=>{const d=reverseView(),w=(a,v)=>d.setInt32(a&0x1fffffff,v,true);w(0x801cd954,${planet});w(0x801cd958,${planet});w(0x80178234,${level});w(0x80177b90,${planet});})()`);
  }
  const deadline=Date.now()+180000;
  while(Date.now()<deadline){const s=await state();if(s.game===7&&s.play===2&&s.players[0]?.state===3&&s.cams===4)break;if(s.game===4)await portTap(0,s.map===0?3:0);else if(s.game===7)await portTap(0,s.level===12?1:3);await sleep(500);}
  const active=await sample('coop-active');
  assert.equal(active.hookError,0);assert.equal(active.game,7);assert.equal(active.versus,0);assert.equal(active.cams,4);assert.equal(active.players[1].state,3);
  const leader=active.players[0],yaw=leader.yaw*Math.PI/180;
  let lastDepth=0;
  for(const p of active.players.slice(1,active.coop)) {
    const depth=(p.x-leader.x)*Math.sin(yaw)+(p.z-leader.z)*Math.cos(yaw);
    assert(depth>lastDepth+200,'Players must start staggered in player order');lastDepth=depth;
  }
  await until(s=>s.markers.slice(0,s.coop).some(mask=>mask!==0),'Friendly player badges');await sample('friendly-markers');
  const steeringStart=await state();await inputPort(1,16,32767);await until(s=>s.frame>steeringStart.frame+24,'Independent steering',60000);await inputPort(1,16,0);const steered=await sample('player-two-steering');assert(Math.abs(steered.players[1].roll)>20);assert(Math.abs(steered.players[0].roll)<1);
  for(let n=0;n<4;n++){for(let p=0;p<active.coop;p++)await inputPort(p,0,1);await sleep(150);for(let p=0;p<active.coop;p++)await inputPort(p,0,0);await sleep(180);}
  await sample('coop-firing');
  const charge=await state();for(let p=0;p<active.coop;p++)await inputPort(p,0,1);await until(s=>s.frame>charge.frame+35,'Charge buildup');await sample('crew-charge-colors');for(let p=0;p<active.coop;p++)await inputPort(p,0,0);
  const beforeBomb=await state();await portTap(1,1);const afterBomb=await sample('player-two-bomb');assert.equal(afterBomb.bombs[1],beforeBomb.bombs[1]-1);assert.equal(afterBomb.bombs[0],beforeBomb.bombs[0]);
  await until(s=>s.frame>active.frame+120,'Co-op simulation stalled',120000);
  if(!args.includes('--fast'))await until(s=>s.frame>active.frame+500,'Sustained co-op simulation',90000);await sample('coop-sustained');

  await until(s=>s.statusTimer===0,'Opening title clears',60000);
  await portTap(0,3);await until(s=>s.play===100,'Shared pause menu');await sleep(2000);await sample('coop-pause');
  await portTap(0,1);await until(s=>s.play===2,'Resume from pause menu');await sample('coop-resumed');

  if(args.includes('--finish')) {
    assert.equal((await state()).level,0,'--finish requires Corneria');
    report.scenario_setup_writes.push({kind:'Corneria NEXT to verify ending'});
    await evaluate(`(()=>{const d=reverseView(),w=(a,v)=>d.setInt32(a&0x1fffffff,v,true),p=d.getUint32(0x178280,true);w(p+0x1c8,6);w(p+0x1f8,0);w(0x8017837c,4);})()`);
    await until(s=>s.game===8,'Co-op Corneria ending',120000);await sample('coop-ending');
  }

  if(args.includes('--deep')) {
    const fixture=async(kind,body)=>{
      report.scenario_setup_writes.push({kind,body});
      await evaluate(`(()=>{const d=reverseView(),w=(a,v)=>d.setInt32(a&0x1fffffff,v,true),h=(a,v)=>d.setInt16((a&0x1fffffff)^2,v,true),b=(a,v)=>d.setUint8((a&0x1fffffff)^3,v),f=(a,v)=>d.setFloat32(a&0x1fffffff,v,true),r=a=>d.getUint32(a&0x1fffffff,true),p=r(0x80178280);${body}})()`);
    };
    await fixture('Disconnect controller 2', 'b(0x800dd8b1,0);');
    await until(s=>s.players[1].state===0&&!s.players[1].draw,'Disconnected teammate leaves');await sample('companion-disconnected');
    await fixture('Reconnect controller 2', 'b(0x800dd8b1,1);');
    await until(s=>s.players[1].state===3&&s.players[1].draw,'Reconnected teammate rejoins');await sample('companion-reconnected');
    await fixture('Teammate knockout; leader protected during test', 'w(p+0x498,30000);w(p+0x4e0+0x264,0);w(p+0x4e0+0x220,10);');
    await until(s=>s.players[1].state===4,'Companion knockout');await sample('companion-down');
    await until(s=>s.players[1].state===3&&s.players[1].shields===255,'Companion respawn',45000);await sample('companion-respawn');
    await fixture('Lethal beam damage to the four live rivals', 'for(let i=4;i<8;i++){const q=0x80163fe0+i*0x2f4;b(q+0xd0,1);h(q+0xd6,1000);h(q+0xd4,1);f(q+0x114+22*4,0);f(q+0x114+23*4,0);h(q+0xc6,0);}');
    await until(s=>s.phase===3,'Co-op departure',90000);await sample('coop-departure');
    const temple=meta.venom_escape==='temple';
    await until(s=>s.level===(temple?6:0)&&s.phase===4&&s.play===2&&s.players[0].state===3&&s.players[1].state===3&&s.cams===4,'Venom escape',120000);
    await sample(temple?'coop-venom-one':'coop-venom-city');
    if(temple){
      await until(s=>s.frame>90,'Venom course running',60000);const course=await sample('venom-golemech');assert.equal(course.boss,2);assert(course.players.slice(0,active.coop).every(p=>p.camera[2]>p.camera[5]+100),'Every rail camera must face forward from its pilot');
      await fixture('Golemech defeat to verify course continues', 'b(0x8016f110,3);h(0x8016f110+0x52,0);');
      await until(s=>s.boss===0,'Golemech defeat');assert.equal((await state()).level,6);
    }
    await fixture('Protect teammate while observing boost and brake', 'w(p+0x4e0+0x498,30000);');
    const beforeBoost=await state(),depth=s=>s.players[1].z-s.players[0].z;
    await inputPort(1,21,32767);await until(s=>s.frame>beforeBoost.frame+20,'Teammate rail boost',60000);
    const boosted=await sample('companion-boost-depth');await inputPort(1,21,0);
    assert(boosted.players[1].boost>0&&depth(boosted)<depth(beforeBoost)-50,'Boost must move the teammate forward independently');
    assert.equal(boosted.players[0].boost,0,'Teammate boost must not speed up the leader');
    await until(s=>Math.abs(s.players[1].boost)<.1&&s.frame>boosted.frame+120,'Boost recovers',60000);
    const settled=await state();await until(s=>s.frame>settled.frame+30,'Depth stays independent',30000);
    assert(Math.abs(depth(await state())-depth(settled))<5,'Depth must not snap back to the formation');
    const beforeBrake=await state();await inputPort(1,22,32767);await until(s=>s.frame>beforeBrake.frame+20,'Teammate rail brake',60000);
    const braked=await sample('companion-brake-depth');await inputPort(1,22,0);
    assert(braked.players[1].boost<0&&depth(braked)>depth(beforeBrake)+50,'Brake must move the teammate backward independently');
    assert.equal(braked.players[0].boost,0,'Teammate brake must not slow the leader');
    if(temple&&args.includes('--course')) {
      const fork=meta.venom_course.endpoint-145000.203125;
      await fixture('First reversed fork, left branch', `const progress=${meta.venom_course.endpoint}-145000.203125-1200;for(let i=0;i<50;i++)b(0x80161b00+i*0x80,0);for(let i=0;i<60;i++)b(0x80163fe0+i*0x2f4,0);let index=0;while(d.getFloat32((${symbols.sCourseObjects}+index*20)&0x1fffffff,true)<progress-200)index++;w(0x80177dc8,index);w(${symbols.sJunction},0);f(0x80177d20,progress);const delta=-progress-d.getFloat32((p+0x7c)&0x1fffffff,true);for(let i=0;i<4;i++){const q=p+i*0x4e0;f(q+0x144,progress);f(q+0x7c,d.getFloat32((q+0x7c)&0x1fffffff,true)+delta);f(q+0x138,d.getFloat32((q+0x138)&0x1fffffff,true)+delta);}f(p+0x74,-250);f(p+0xac,0);f(p+0xb8,0);f(p+0xb4,0);w(p+0x210,0);w(p+0x498,30000);`);
      await until(s=>s.path>fork+1200,'Reversed fork selection',60000);
      assert.equal((await state()).players[0].pathTarget,-4200);
      await until(s=>Math.abs(s.players[0].pathX+4200)<5,'Reversed fork follows lane',90000);
      const forkState=await sample('course-left-fork');
      assert(forkState.players.slice(1,active.coop).every(p=>Math.abs(p.pathX-forkState.players[0].pathX)<1),'Pilots must share the selected route through a fork');
      for(const progress of [meta.venom_course.temple_exit-1500, meta.venom_course.temple_exit+8000, 600000]) {
        await fixture('Course traversal sample at '+progress, `const progress=${progress};for(let i=0;i<50;i++)b(0x80161b00+i*0x80,0);for(let i=0;i<60;i++)b(0x80163fe0+i*0x2f4,0);let index=0;const objects=${symbols.sCourseObjects};while(d.getFloat32((objects+index*20)&0x1fffffff,true)<progress-200)index++;w(0x80177dc8,index);f(0x80177d20,progress);const delta=-progress-d.getFloat32((p+0x7c)&0x1fffffff,true);for(let i=0;i<4;i++){const q=p+i*0x4e0;f(q+0x144,progress);f(q+0x7c,d.getFloat32((q+0x7c)&0x1fffffff,true)+delta);f(q+0x138,d.getFloat32((q+0x138)&0x1fffffff,true)+delta);w(q+0x498,30000);}`);
        const start=await state();await until(s=>s.frame>start.frame+90,'Course section '+progress,60000);const section=await sample('course-'+Math.floor(progress));assert(section.path>progress);assert.equal(section.level,6);
      }
    }
    if(temple)await fixture('Accelerate reversed course to its endpoint', `const length=d.getFloat32(${symbols.gVenomEscapeLength}&0x1fffffff,true);f(0x80177d20,length-2000);f(p+0x144,length-2000);f(p+0x7c,-length+2000);f(p+0x138,-length+2000);w(p+0x498,30000);`);
    else await fixture('City waterfall outcome for the Bolse route', 'w(p+0x1c8,6);w(p+0x1f8,0);w(0x8017837c,4);b(0x80177930,1);');
    await until(s=>s.game===4&&s.mapInitialized===2&&s.mission===1,'Co-op mission completion',120000);const map=await sample('coop-map-after-venom');assert.equal(map.coop,active.coop);assert.equal(map.next,2);
    for(const level of [17,12,2,14,1,0]) {
      const end=Date.now()+180000;
      while(Date.now()<end){const s=await state();if(s.game===7&&s.level===level&&s.play===2&&s.players[0]?.state===3&&s.cams===4)break;if(s.game===4)await portTap(0,s.map===0?3:0);else if(s.game===7&&s.players[0]?.state===2)await portTap(0,s.level===12?1:3);await sleep(700);}
      const stage=await sample('coop-stage-'+level);assert.equal(stage.level,level);assert.equal(stage.cams,4);assert.equal(stage.coop,active.coop);assert(stage.players.slice(0,active.coop).every(p=>p.state===3));
      await fixture('Protect leader during stage observation', 'w(p+0x498,30000);');
      await until(s=>s.frame>stage.frame+75,'Stage '+level+' simulation',60000);
      await sample('coop-stage-'+level+'-running');
      if(level===12)assert.equal(stage.players[1].form,1,'Titania companion must use the Landmaster');
      await fixture('Stage end to exercise native NEXT and map progression', 'w(p+0x1c8,6);w(p+0x1f8,0);w(0x8017837c,4);b(0x80177930,0);b(0x800d3180+r(0x80178234),1);');
      if(level===0){await until(s=>s.game===8,'Co-op Corneria ending',120000);await sample('coop-ending');}
      else {await until(s=>s.game===4&&s.mapInitialized===2&&s.mission===stage.mission+1,'Co-op map after '+level,120000);await sample('coop-map-after-'+level);}
    }
  }
  }
  const final=await state();assert(final.graphics[0]<0x3000&&final.graphics[1]<0x1000&&final.graphics[2]<0x200,'Co-op graphics capacity exceeded');report.graphics_peak=final.graphics;
  report.passed=true;console.log('PASS local multiplayer input and requested campaign coverage');

}catch(error){
  report.error=String(error);process.exitCode=1;console.error(error);
  if(state)try{report.last_state=await state();console.log('failure state',JSON.stringify(report.last_state));}catch{}
  if(evaluate)try{report.fault=await evaluate(`(()=>{const d=reverseView(),w=a=>d.getUint32(a&0x1fffffff,true),t=w(0xc7eb4);const sp=t?w(t+0xf4):0;return {thread:t,context:t?Array.from({length:80},(_,i)=>w(t+0x20+i*4)):[],stack:sp?Array.from({length:256},(_,i)=>w(sp+i*4)):[]};})()`);}catch{}
  if(call)try{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,'failure.png'),Buffer.from(s.data,'base64'));}catch{}
}finally{
  await writeFile(join(output,'browser-log.json'),JSON.stringify(browserLog,null,2)+'\n');
  await writeFile(join(output,'proof.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();chrome.kill();server.closeAllConnections();await new Promise(r=>server.close(r));
}
