import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {startBolseServer} from './serve_bolse_rom.mjs';

const args=process.argv.slice(2);
const option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/rom/starwolf64-reverse.z64'));
const output=resolve(option('--output','build/rom/reverse-campaign/radio-proof'));
const meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
assert(meta.campaign_symbols,'ROM metadata is missing campaign_symbols');
const address={game:0x80177834,play:0x80177854,frame:0x80177db0,
  level:0x80178234,player:0x80178280,mission:0x80177b48,missionPlanets:0x80177b90,
  mapInitialized:0x80177b40,map:0x801cd944,current:0x801cd954,
  magic:0x80720000,venom:meta.campaign_symbols.gVenomMissionPhase,csFrame:0x80177a80};
const report={rom,rom_sha256:createHash('sha256').update(await readFile(rom)).digest('hex'),
  core:'parallel_n64',smoke_ram_writes:false,scenario_setup_writes:[],samples:[],hardware_verified:false,passed:false,
  scope:'Controller-only boot and natural intro dialogue layout; no RAM writes.'};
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
      const d=reverseView(),a=reverseAddress,w=p=>d.getUint32(p&0x1fffffff,true);
      const p=w(a.player)&0x1fffffff,valid=p>0&&p<0x400000;
      return {mem:w(0x318),magic:w(a.magic),game:w(a.game),play:w(a.play),
        frame:w(a.frame),level:w(a.level),player:p,playerState:valid?w(p+0x1c8):null,
        hookError:w(a.magic+12),venom:w(a.venom),csFrame:w(a.csFrame),
        mission:w(a.mission),missionPlanets:Array.from({length:7},(_,i)=>w(a.missionPlanets+i*4)),
        mapInitialized:w(a.mapInitialized),map:w(a.map),current:w(a.current)};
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

  const layout=()=>evaluate(`(()=>{const d=reverseView(),w=p=>d.getUint32(p&0x1fffffff,true),f=p=>d.getFloat32(p&0x1fffffff,true);return {game:w(0x80177834),radio:w(0x8017829c),chars:w(0x801782d8),speaker:f(0x80177d68),portrait:w(0x801782a4),printX:w(0x80178728),printY:w(0x8017872c),boxX:f(0x80178730),boxY:f(0x80178734),boxScaleX:f(0x80178738),portraitX:f(0x8017873c),portraitY:f(0x80178740)};})()`);
  const deadline=Date.now()+180000;let message;
  while(Date.now()<deadline){
    const s=await state();message=await layout();
    if(s.game===7&&message.radio===4&&message.chars>=8)break;
    if(s.game===4&&Date.now()-lastControl>1200){await tap(s.map===0?3:0);lastControl=Date.now();}
    await sleep(100);
  }
  assert.equal(message.game,7);assert.equal(message.radio,4,'No natural intro dialogue');
  report.dialogue=message;await shot('intro-dialogue');
  console.log('Dialogue layout:',JSON.stringify(message));
  for(const [key,value] of Object.entries({printX:79,printY:180,boxX:74,boxY:178,portraitX:26,portraitY:178})){
    assert.equal(message[key],value,'Incorrect dialogue '+key);
  }
  assert(Math.abs(message.boxScaleX-4.53)<0.001,'Incorrect dialogue box width');
  report.passed=true;
  console.log('PASS natural intro dialogue layout');
}catch(error){
  report.error=String(error);process.exitCode=1;console.error(error);
  if(state)try{report.last_state=await state();}catch{}
  if(evaluate)try{report.fault=await evaluate(`(()=>{const d=reverseView(),w=a=>d.getUint32(a&0x1fffffff,true),t=w(0xc7eb4);return {thread:t,pc:t?w(t+0x11c):null,cause:t?w(t+0x120):null,badAddress:t?w(t+0x124):null,context:t?Array.from({length:80},(_,i)=>w(t+0x20+i*4)):[]};})()`);}catch{}
  if(call)try{const s=await call('Page.captureScreenshot',{format:'png'});await writeFile(join(output,'failure.png'),Buffer.from(s.data,'base64'));}catch{}
}finally{
  await writeFile(join(output,'browser-log.json'),JSON.stringify(browserLog,null,2)+'\n');
  await writeFile(join(output,'proof.json'),JSON.stringify(report,null,2)+'\n');
  ws?.close();chrome.kill();await new Promise(r=>server.close(r));
}
