import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2),option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/bolse/starwolf64-bolse-experimental.z64'));
const output=resolve(option('--output','build/bolse/proof'));
const meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
const symbols=meta.symbols;
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),core:'parallel_n64',smoke_ram_writes:false,scenario_setup_writes:[],samples:[]};
await mkdir(output,{recursive:true});
const {server,url}=await startBolseServer({rom});
const profile=await mkdtemp(join(output,'chrome-'));
const chrome=spawn('/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ws,evaluate,call;
try {
  let port;
  for(let i=0;i<100;i++){try{port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break;}catch{}await sleep(100)}
  assert(port,'Chromium did not start');
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((yes,no)=>{ws.onopen=yes;ws.onerror=no});
  let sequence=0;const pending=new Map();
  ws.onmessage=e=>{const m=JSON.parse(e.data),p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)};
  call=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method))},30000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}))});
  evaluate=async expression=>{const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
  await call('Runtime.enable');await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:940,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url});
  let ready=false;
  for(let i=0;i<180;i++){try{ready=await evaluate('!!(window.EJS_emulator?.started&&EJS_emulator.gameManager?.Module?.HEAPU8&&window.findRadioRam)')}catch{}if(ready)break;await sleep(500)}
  assert(ready,'N64 emulator did not boot');
  await evaluate(`(()=>{
    const h=EJS_emulator.gameManager.Module.HEAPU8,b=findRadioRam(h);if(b===null)throw Error('RDRAM not found');
    window.bolseRam=b;window.bolseSymbols=${JSON.stringify(symbols)};
    window.bolseView=()=>new DataView(EJS_emulator.gameManager.Module.HEAPU8.buffer,bolseRam);
    window.bolseState=()=>{
      const d=bolseView(),w=a=>d.getUint32(a&0x1fffffff,true),f=a=>d.getFloat32(a&0x1fffffff,true),h=a=>d.getInt16((a&0x1fffffff)^2,true),byte=a=>d.getUint8((a&0x1fffffff)^3);
      const p=w(0x178280)&0x1fffffff,valid=p>0&&p<0x400000;
      const pads=Array.from({length:8},(_,i)=>{const a=(bolseSymbols.sStationDockPads&0x1fffffff)+i*20;return {x:f(a),y:f(a+4),z:f(a+8),angle:f(a+12),pilot:w(a+16)}});
      return {mem:w(0x318),game:w(0x177834),play:w(0x177854),frame:w(0x177db0),level:w(0x178234),p,state:valid?w(p+0x1c8):null,pos:valid?[f(p+0x74),f(p+0x78),f(p+0x7c)]:null,vel:valid?[f(p+0xc0),f(p+0xc4),f(p+0xc8)]:null,roll:valid?f(p+0xf8):null,csTimer:valid?w(p+0x1f8):null,proof:Array.from({length:12},(_,i)=>w(0x400000+i*4)),bosses:[0,1].map(i=>({status:byte(0x16f110+i*0x408),hp:h(0x16f110+i*0x408+0xc2)})),target:{status:byte(0x163fe0+10*0x2f4),hp:h(0x163fe0+10*0x2f4+0xce),dmgType:byte(0x163fe0+10*0x2f4+0xd0),damage:h(0x163fe0+10*0x2f4+0xd6)},shots:Array.from({length:16},(_,i)=>({status:byte(0x174050+i*0x70),id:h(0x174050+i*0x70+2),source:w(0x174050+i*0x70+0x68)})).filter(s=>s.status),pads,lowering:f(bolseSymbols.sStationPadLowering),allyPhase:f(bolseSymbols.sBolseGroundAllies)};
    };
  })()`);
  const state=()=>evaluate('(()=>{const s=bolseState(),d=bolseView();s.target.source=d.getInt16((0x163fe0+10*0x2f4+0xd4)^2,true);return {...s,boostMeter:s.p?d.getFloat32(s.p+0x2bc,true):null,boostCooldown:s.p?d.getUint32(s.p+0x2b4,true):null}})()');
  const shot=async name=>{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,name+'.png'),Buffer.from(s.data,'base64'))};
  const input=(button,value)=>evaluate(`EJS_emulator.gameManager.simulateInput(0,${button},${value})`);
  const until=async(predicate,label,ms=30000)=>{const end=Date.now()+ms;let s;while(Date.now()<end){s=await state();if(predicate(s))return s;await sleep(100)}throw Error(label+': '+JSON.stringify(s))};
  const frames=async n=>{const before=await state();return until(s=>s.game!==7||s.frame>=before.frame+n,'Frame progression stalled',30000)};
  const boot=await until(s=>s.level===17&&s.game===7&&s.play===2&&s.state===3&&s.proof[1]>0,'Bolse did not reach active flight',180000);
  console.log('Active Bolse',JSON.stringify({mem:boot.mem,frame:boot.frame,proof:boot.proof}));
  assert.equal(boot.mem,0x800000,'Expansion Pak RAM was not enabled');
  assert.equal(boot.proof[0],0x424f4c53);
  assert(boot.proof[4]>0&&boot.proof[5]>0&&boot.proof[6]>0&&boot.proof[7]>0,'Station mesh is empty');
  assert(boot.bosses.every(b=>b.status&&b.hp>0),'Both robot bosses must be alive');
  report.boot=boot;await shot('entrance');
  const inside=await until(s=>s.proof[8]&&s.pos[2]<3000,'Natural flight did not enter habitat',60000);
  assert(inside.proof[2]>boot.proof[2]+60&&inside.proof[3]>boot.proof[3]+60,'Station update/draw counters did not advance');
  assert.notEqual(inside.allyPhase,boot.allyPhase,'Ground allies did not move');
  report.interior=inside;await shot('interior-pigma');
  await input(16,32767);const rolled=await frames(20);await input(16,0);
  assert(Math.abs(rolled.roll-inside.roll)>20,'6DOF roll did not respond');
  report.controller_roll=rolled;await shot('roll');
  await input(0,1);const firing=await until(s=>s.shots.some(p=>p.source===0),'Player laser did not spawn',10000);await input(0,0);
  report.controller_fire=firing;
  await input(22,32767);report.controller_brake=await frames(20);await input(22,0);
  assert(Math.hypot(...report.controller_brake.vel)<=24,'Brake did not reach docking speed');
  await until(s=>s.boostMeter===0&&!s.boostCooldown,'Brake meter did not recover');
  await input(21,32767);report.controller_boost=await frames(20);await input(21,0);
  assert(Math.hypot(...report.controller_boost.vel)>40,'Boost did not increase flight speed');
  await until(s=>s.boostMeter===0&&!s.boostCooldown,'Boost meter did not recover');
  report.read_only_smoke_passed=true;

  if(!args.includes('--smoke-only')) {
    report.scenario_setup_writes.push('Arrange a stationary hostile in front of the player; hold the real fire control and observe health/status changes.');
    await evaluate(`(()=>{const d=bolseView(),p=d.getUint32(0x178280,true)&0x1fffffff,a=0x163fe0+10*0x2f4;const f=(o,v)=>d.setFloat32(o,v,true);for(const o of [0xe4,0xe8,0xec,0xf8,0x110,0x114,0x120,0x12c,0x130,0x4d8])f(p+o,0);f(p+0x74,0);f(p+0x78,0);f(p+0x7c,1500);f(p+0x138,1500);for(let i=0;i<3;i++){f(a+4+i*4,i===2?500:0);f(a+0xe8+i*4,0)}d.setUint32(a+0x24,bolseSymbols.Bolse_StationEventUpdate,true);d.setInt16((a+0xce)^2,32,true);f(a+0x10c,0)})()`);
    const targetBefore=await state();
    let hit;
    for(let attempt=0;attempt<5&&!hit;attempt++) {
      await input(0,1);await frames(3);await input(0,0);await frames(3);
      const sample=await state();if(sample.target.dmgType&&sample.target.damage>0&&sample.target.source===1)hit=sample;
    }
    assert(hit,'Real laser collision did not mark the arranged hostile for damage');
    await evaluate(`bolseView().setUint32(0x163fe0+10*0x2f4+0x24,bolseSymbols.Bolse_StationFighterUpdate,true)`);
    const damaged=await until(s=>s.target.hp<targetBefore.target.hp||!s.target.status,'Hostile did not process laser damage',10000);
    report.hostile_laser_damage={before:targetBefore.target,after:damaged.target};await shot('laser-damage');

    report.scenario_setup_writes.push('Set both robot backpack HP values to zero to test the post-combat docking sequence without a full boss fight.');
    await evaluate(`(()=>{const d=bolseView();for(let i=0;i<2;i++)d.setInt16((0x16f110+i*0x408+0xc2)^2,0,true)})()`);
    await until(s=>s.proof[9]===1,'Defeated bosses did not unlock docking');
    await until(s=>s.boostMeter===0&&!s.boostCooldown,'Brake meter did not recover before docking');
    await input(22,32767);await frames(20);
    report.scenario_setup_writes.push('Move the braked player above assigned port 1, then let the cartridge capture, land, and lower the lift.');
    await evaluate(`(()=>{const d=bolseView(),p=d.getUint32(0x178280,true)&0x1fffffff,a=bolseSymbols.sStationDockPads&0x1fffffff,angle=d.getFloat32(a+12,true)*Math.PI/180;const f=(o,v)=>d.setFloat32(o,v,true);for(const o of [0xe4,0xe8,0xec,0xf8,0x114,0x120,0x12c,0x130,0x4d8])f(p+o,0);f(p+0x74,d.getFloat32(a,true)-Math.sin(angle)*350);f(p+0x78,d.getFloat32(a+4,true)+Math.cos(angle)*350);f(p+0x7c,d.getFloat32(a+8,true)+200);f(p+0x138,d.getFloat32(a+8,true)+200);d.setInt32(p+0x1c8,3,true)})()`);
    const captured=await until(s=>s.state===7,'Braked ship did not dock',20000);await input(22,0);
    console.log('Dock captured',JSON.stringify({frame:captured.frame,state:captured.state}));
    report.dock_captured=captured;await shot('docking');
    const lowered=await until(s=>s.lowering<-100,'Docking lift did not lower',45000);
    report.dock_lowered=lowered;await shot('landed-lift');
    const continued=await until(s=>s.level!==17,'Mission did not continue after docking',45000);
    assert.equal(continued.level,6,'Docked Bolse did not continue to Venom 1');
    await until(s=>s.level===6&&s.game===7&&s.play===2&&s.state===3,'Venom 1 did not reach active flight',60000);
    await input(22,32767);report.venom_brake=await frames(20);await input(22,0);
    report.continued=continued;
    report.docking_scenario_passed=true;
  }
  report.core_settings=await evaluate('EJS_emulator.getCoreSettings()');
  report.hardware_verified=false;report.passed=true;
  console.log('PASS: custom N64 Bolse gameplay'+(report.docking_scenario_passed?', real laser damage and docking/lift/continuation':''));
}catch(error) {
  report.error=String(error);report.passed=false;
  if(evaluate)try{report.fault=await evaluate(`(()=>{const d=bolseView(),w=a=>d.getUint32(a&0x1fffffff,true),t=w(0xc7eb4);return {thread:t,context:t?Array.from({length:80},(_,i)=>w(t+0x20+i*4)):[],brakeHook:w(0xb2cb8),boostHook:w(0xb269c)}})()`)}catch{}
  if(call)try{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,'failure.png'),Buffer.from(s.data,'base64'))}catch{}
  process.exitCode=1;console.error(error);
}finally {
  await writeFile(join(output,'proof.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();chrome.kill();await new Promise(r=>server.close(r));
}
