import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2);
const option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-reverse.z64'));
const output=resolve(option('--output','build/rom/reverse-campaign/titania-proof'));
const meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
const symbols={...meta.symbols,...meta.campaign_symbols};
assert(symbols.sReverseTitania,'ROM metadata lacks native Titania state');
const address={game:0x80177834,nextGame:0x80161a32,lastGame:0x80161a34,play:0x80177854,
  frame:0x80177db0,level:0x80178234,player:0x80178280,mission:0x80177b48,
  missionPlanets:0x80177b90,missionStatus:0x80177930,mapInitialized:0x80177b40,
  map:symbols.sMapState,magic:0x80720000,titania:symbols.sReverseTitania,
  bosses:0x8016f110,segments:0x800e1fd0};
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),
  core:'parallel_n64',scenario_setup_writes:[],samples:[],hardware_verified:false,passed:false,
  scope:'Controller boot and actual Titania intro/vehicle selection; disclosed mission-entry, boss-spawn, timer and damage fixtures exercise native phase transitions. Not a complete unaided level playthrough.'};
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
      const d=reverseView(),a=reverseAddress,w=p=>d.getUint32(p&0x1fffffff,true),
        h=p=>d.getUint16((p&0x1fffffff)^2,true),b=p=>d.getUint8((p&0x1fffffff)^3),
        f=p=>d.getFloat32(p&0x1fffffff,true),p=w(a.player)&0x1fffffff,t=a.titania;
      return {game:w(a.game),play:w(a.play),level:w(a.level),frame:w(a.frame),magic:w(a.magic),
        nextGame:h(a.nextGame),mapInitialized:w(a.mapInitialized),map:w(a.map),player:p,
        playerState:p?w(p+0x1c8):null,form:p?w(p+0x1cc):null,
        phase:w(t),introFrame:w(t+4),vehicle:w(t+8),confirmed:w(t+12),phaseFrame:w(t+16),
        health:d.getInt32((t+20)&0x1fffffff,true),nodes:[0,1,2,3].map(i=>w(t+24+i*4)),
        line:w(t+40),lineFrame:w(t+44),released:w(t+48),goras:w(t+56),
        scene:w(0x80177820),bossInit:h(a.bosses+0x88),bossStatus:b(a.bosses),bossId:h(a.bosses+2),outcome:b(a.missionStatus),
        segment3:w(a.segments+12),hookError:w(a.magic+12),slippy:w(0x801778b0+8),
        greatFoxIntact:b(0x80177b8c)};
    };
  })()`);
  state=()=>evaluate('reverseState()');
  const shot=async name=>{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,name+'.png'),Buffer.from(s.data,'base64'));};
  const input=(button,value)=>evaluate(`EJS_emulator.gameManager.simulateInput(0,${button},${value})`);
  const tap=async(button,ms=120)=>{await input(button,button>=16?32767:1);await sleep(ms);await input(button,0);await sleep(180);};
  const until=async(predicate,label,ms=30000)=>{const end=Date.now()+ms;let s;while(Date.now()<end){s=await state();if(predicate(s))return s;await sleep(100);}throw Error(label+': '+JSON.stringify(s));};

  let boot,lastControl=0;const deadline=Date.now()+180000;
  while(Date.now()<deadline){
    boot=await state();
    if(boot.game===4&&boot.magic===0x52565253&&boot.mapInitialized===2)break;
    if(Date.now()-lastControl>900){if(boot.game===2)await tap(3);else if(boot.game===3)await tap(0);lastControl=Date.now();}
    await sleep(100);
  }
  assert.equal(boot.game,4,'Natural input failed to boot campaign map');
  assert.equal(boot.hookError,0,'Campaign hook validation failed');
  report.boot=boot;

  const fixture=async(kind,writes,body)=>{
    report.scenario_setup_writes.push({kind,writes});
    await evaluate(`(()=>{const d=reverseView(),a=reverseAddress,
      w=(p,v)=>d.setInt32(p&0x1fffffff,v,true),h=(p,v)=>d.setUint16((p&0x1fffffff)^2,v,true),
      b=(p,v)=>d.setUint8((p&0x1fffffff)^3,v),f=(p,v)=>d.setFloat32(p&0x1fffffff,v,true),
      r=p=>d.getUint32(p&0x1fffffff,true),p=r(a.player)&0x1fffffff,t=a.titania;${body}})()`);
  };
  const sample=async(label)=>{const s=await state();assert.equal(s.hookError,0);report.samples.push({label,...s});await shot(label);return s;};
  async function enter(vehicle){
    await fixture('mission-entry',['all persistent player-noise forms=NONE before mission jump','gNextLevel=12','gNextLevelPhase=0','gNextGameState=7','mission route seed'],
      'for(let i=0;i<4;i++)b(0x8014b8bc+i*0x70,255);h(0x80161a30,12);h(0x80161a2e,0);h(a.lastGame,4);w(a.mission,0);w(a.missionPlanets,10);h(a.nextGame,7);');
    await until(s=>s.game===7&&s.level===12&&s.play===2&&s.playerState===2&&!s.confirmed,'Titania selector did not appear',90000);
    await sample(vehicle===0?'wolfen-selector':'landmaster-selector');
    await tap(vehicle===0?0:1);
    const chosen=await until(s=>s.confirmed&&s.vehicle===vehicle,'Vehicle selection input failed');
    assert.equal(chosen.form,vehicle);await sample(vehicle===0?'wolfen-briefing':'landmaster-briefing');
    await until(s=>s.playerState===3,'Native Titania briefing/intro did not finish',120000);
    const active=await sample(vehicle===0?'wolfen-active':'landmaster-active');
    if(vehicle===0)assert.equal(active.segment3,(symbols.D_arwing_3015AF4-0x15af4)&0x1fffffff);
    await until(s=>s.frame>=active.frame+120,'Active Titania frames stalled');
  }
  async function spawnGoras(){
    await fixture('Goras object spawn',['early-stage scenery/sprites/actors/effects cleared before boss asset swap','object stream moved to its end sentinel to model arrival at the boss','gBosses[0] cleared','status=OBJ_INIT','id=306','ObjectInfo from stock table','index=0','position from active player'],
      `const objects=r(0x80178310)&0x1fffffff;let end=0;while(end<10000&&d.getInt16((objects+end*20+16)^2,true)>=0)end++;if(end===10000)throw Error('Titania object stream has no sentinel');w(0x80177dc8,end);
       for(const [base,stride,count] of [[0x80161b00,0x80,50],[0x80163400,0x4c,40],[0x80163fe0,0x2f4,60],[0x80170130,0x8c,100]])for(let i=0;i<count;i++)b(base+i*stride,0);
       const q=a.bosses;for(let i=0;i<0x408;i+=4)w(q+i,0);
       for(let i=0;i<0x24;i+=4)w(q+0x1c+i,r(0x800cc124+306*0x24+i));
       h(q+2,306);w(q+0x40,0);f(q+0xc,d.getFloat32(p+0x138,true)-1500);b(q,1);`);
    const escort=await until(s=>s.phase===1&&s.bossStatus===2&&s.goras!==0,'Stock Goras init/native escort did not start',60000);
    assert.equal(escort.health,600);await sample('goras-escort-'+escort.form);
    await until(s=>s.phaseFrame>=escort.phaseFrame+30,'Escort simulation stalled');
  }
  await enter(0);await spawnGoras();
  await fixture('escort-clock acceleration',['sReverseTitania.frame=2099'], 'w(t+16,2099);');
  await until(s=>s.phase===4&&s.playerState===7,'Escort did not enter reunion');
  await sample('goras-reunion');
  await fixture('reunion-page acceleration',['sReverseTitania.line=2','lineFrame=0'], 'w(t+40,2);w(t+44,0);');
  await until(s=>s.released===1,'Reunion did not release Slippy');
  const released=await sample('slippy-released');assert.equal(released.slippy,255);
  await fixture('reunion-page acceleration',['sReverseTitania.line=15','lineFrame=149'], 'w(t+40,15);w(t+44,149);');
  const success=await until(s=>s.phase===5&&s.outcome===1,'Reunion did not finish accomplished');
  report.success=success;await sample('titania-accomplished');

  await enter(1);await spawnGoras();
  await fixture('Goras lethal damage',['boss.dmgType=1','boss.damage=600'], 'b(a.bosses+0x62,1);h(a.bosses+0x64,600);');
  await until(s=>s.phase===2,'Lethal damage did not enter Goras loss');await sample('goras-lost');
  await fixture('loss-clock acceleration',['sReverseTitania.frame=179'], 'w(t+16,179);');
  await until(s=>s.phase===3,'Goras loss did not spawn Great Fox');
  await until(s=>s.phase===3&&s.phaseFrame>=90,'Great Fox battle did not advance past the loss explosion');
  await sample('great-fox-battle');
  for(let i=0;i<4;i++){
    await fixture('Great Fox node damage',['phase frame=180 exposed window','boss.dmgType=1','boss.damage=100','boss.dmgPart='+i],
      `w(t+16,180);b(a.bosses+0x62,1);h(a.bosses+0x64,100);h(a.bosses+0x66,${i});`);
    await until(s=>s.nodes[i]===0,'Great Fox node '+i+' did not accept damage');
  }
  const failed=await until(s=>s.phase===5&&s.outcome===0,'Great Fox defeat did not finish mission complete');
  report.failure_branch=failed;assert.equal(failed.greatFoxIntact,0);await sample('great-fox-defeated');
  report.passed=true;
  console.log('PASS Titania cartridge vehicle entry, Goras reunion, and Great Fox failure branch (disclosed fixtures)');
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
