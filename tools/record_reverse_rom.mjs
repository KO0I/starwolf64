#!/usr/bin/env node
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn, spawnSync} from 'node:child_process';
import {mkdir, mkdtemp, readFile, writeFile, copyFile, rm} from 'node:fs/promises';
import {resolve, join, dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {startBolseServer} from './serve_bolse_rom.mjs';

const root=fileURLToPath(new URL('../',import.meta.url));
export const buttons={fire:0,bomb:1,start:3,r:11,z:12,right:16,left:17,down:18,up:19,
  'c-right':20,'c-left':21,'c-down':22,'c-up':23};
const fields=new Set(['game','play','frame','level','playerState','map','mapInitialized','current','mission','venom','csFrame']);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const finite=(n,min,max)=>typeof n==='number'&&Number.isFinite(n)&&n>=min&&n<=max;

export function validatePlan(plan){
  assert(plan&&plan.version===1&&Array.isArray(plan.steps)&&plan.steps.length>0,'Plan needs version: 1 and nonempty steps');
  for(const [i,step] of plan.steps.entries()){
    assert(step&&typeof step==='object',`Invalid step ${i}`);
    const kinds=['navigate','hold','waitMs','waitFor','screenshot'].filter(k=>Object.hasOwn(step,k));
    assert.equal(kinds.length,1,`Step ${i} needs exactly one action`);
    assert(Object.keys(step).every(k=>[...kinds,'label','durationMs','timeoutMs','skipIntro'].includes(k)),`Unknown field in step ${i}`);
    if(step.label!==undefined)assert(typeof step.label==='string','label must be text');
    if(step.navigate!==undefined){
      assert(['map','flight'].includes(step.navigate),'navigate must be map or flight');
      if(step.skipIntro!==undefined)assert(typeof step.skipIntro==='boolean','skipIntro must be boolean');
    }
    if(step.hold!==undefined){
      assert(step.hold&&typeof step.hold==='object'&&!Array.isArray(step.hold),'hold must map button names to strengths');
      for(const [name,value] of Object.entries(step.hold))assert(Object.hasOwn(buttons,name)&&finite(value,0,1),`Invalid button or strength: ${name}`);
      assert(finite(step.durationMs,1,3600000),'hold needs durationMs between 1 and 3600000');
    }
    if(step.waitMs!==undefined)assert(finite(step.waitMs,1,3600000),'Invalid waitMs');
    if(step.waitFor!==undefined){
      assert(step.waitFor&&typeof step.waitFor==='object'&&!Array.isArray(step.waitFor)&&Object.keys(step.waitFor).length,'waitFor needs game-state fields');
      for(const [key,value] of Object.entries(step.waitFor))assert(fields.has(key)&&Number.isInteger(value),`Unknown state or noninteger value: ${key}`);
    }
    if(step.screenshot!==undefined)assert(typeof step.screenshot==='string','screenshot must be a label');
    if(step.timeoutMs!==undefined)assert(finite(step.timeoutMs,1,3600000),'Invalid timeoutMs');
  }
  return plan;
}
export const introPlan={version:1,name:'Venom intro and flight',steps:[
  {navigate:'map',label:'Campaign map'},
  {waitMs:2500},
  {screenshot:'Venom selected'},
  {navigate:'flight',timeoutMs:300000,label:'Full Venom intro'},
  {screenshot:'Active flight'},
  {hold:{fire:1},durationMs:4000,label:'Fire'},
  {hold:{fire:1,right:.25},durationMs:1500,label:'Turn right'},
  {hold:{fire:1,left:.25},durationMs:1500,label:'Turn left'},
  {hold:{'c-down':1},durationMs:700,label:'Brake'},
  {waitMs:3500},
  {hold:{'c-left':1},durationMs:700,label:'Boost'},
  {waitMs:2500},
  {screenshot:'Flight sequence complete'}
]};

export function frameList(frames,endMs){
  assert(frames.length,'No frames were captured');
  return frames.map((f,i)=>`file 'frames/${String(i).padStart(6,'0')}.png'\nduration ${Math.max(.001,((frames[i+1]?.ms??endMs)-f.ms)/1000).toFixed(6)}\n`).join('')+
    `file 'frames/${String(frames.length-1).padStart(6,'0')}.png'\n`;
}

function command(binary,args,options={}){
  return new Promise((yes,no)=>{
    const child=spawn(binary,args,{stdio:['ignore','ignore','pipe'],...options});let stderr='';
    child.stderr.on('data',b=>{stderr=(stderr+b).slice(-12000)});
    child.on('error',no);child.on('close',code=>code===0?yes():no(Error(`${binary} exited ${code}: ${stderr}`)));
  });
}

async function connectChrome(profile,headed){
  const chrome=spawn(process.env.CHROMIUM||'/usr/bin/chromium',[
    ...(!headed?['--headless']:[]),'--no-sandbox','--disable-dev-shm-usage',
    '--use-angle=swiftshader','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required',
    '--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
  let launchError;chrome.on('error',e=>launchError=e);
  try{
    let port;
    for(let i=0;i<100;i++){
      if(launchError)throw launchError;
      if(chrome.exitCode!==null)throw Error('Chromium exited before opening its debugger');
      try{port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break}catch{}
      await sleep(100);
    }
    assert(port,'Chromium did not start');
    const targets=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
    await new Promise((yes,no)=>{ws.onopen=yes;ws.onerror=no});
    let id=0;const pending=new Map();
    const rejectPending=()=>{for(const p of pending.values()){clearTimeout(p.timer);p.reject(Error('Browser connection closed'))}pending.clear()};
    ws.onclose=rejectPending;ws.onerror=rejectPending;
    ws.onmessage=e=>{const m=JSON.parse(e.data),p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)};
    const call=(method,params={})=>new Promise((resolve,reject)=>{
      const n=++id,timer=setTimeout(()=>{pending.delete(n);reject(Error('CDP timeout: '+method))},30000);
      pending.set(n,{resolve,reject,timer});ws.send(JSON.stringify({id:n,method,params}));
    });
    const evaluate=async expression=>{
      const r=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});
      if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;
    };
    return {call,evaluate,async close(){ws.close();rejectPending();chrome.kill();await Promise.race([new Promise(r=>chrome.once('exit',r)),sleep(3000)]);if(chrome.exitCode===null)chrome.kill('SIGKILL')}};
  }catch(e){chrome.kill();throw e}
}

function gallery(report){
  const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  return `<!doctype html><html lang="en"><meta charset="utf-8"><title>Reverse campaign recording</title>
<style>body{max-width:1000px;margin:32px auto;padding:0 20px;background:#10151c;color:#e5ebf0;font:16px system-ui}video{width:100%;max-width:800px}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}img{width:100%}a{color:#8fe4b3}figure{margin:0}figcaption{padding:8px}code{overflow-wrap:anywhere}</style>
<h1>${esc(report.name)}</h1><p>${esc(report.status)} · ${report.durationSeconds?.toFixed(1)||0}s · ${report.frames} frames · silent video</p>
${report.video?'<video controls src="playthrough.mp4"></video>':''}
<p><a href="manifest.json">Run details</a> · <a href="inputs.json">Controller log</a>${report.gif?' · <a href="preview.gif">GIF preview</a>':''}</p>
<p>ROM SHA-256: <code>${esc(report.romSha256)}</code></p>${report.error?`<p>${esc(report.error)}</p>`:''}
<h2>Screenshot timeline</h2><section>${report.screenshots.map(s=>`<figure><a href="${s.file}"><img loading="lazy" src="${s.file}" alt="${esc(s.label)}"></a><figcaption>${(s.ms/1000).toFixed(1)}s — ${esc(s.label)}</figcaption></figure>`).join('')}</section></html>`;
}

export async function main(args=process.argv.slice(2)){
  const help=`Record a local reverse-campaign N64 playthrough (controller input only).
node tools/record_reverse_rom.mjs [options]
  --rom PATH             ROM and adjacent build JSON (default build/rom/starwolf64-reverse.z64)
  --output DIR           New output directory (refuses existing directories)
  --script PATH          Version 1 JSON sequence; default: title/map/full intro/short flight
  --fps N                Capture rate, 1–30 (default 12)
  --seconds N            Maximum recording time, 1–7200 (default 420)
  --screenshots N        Screenshot interval in seconds (default 5)
  --gif                  Also export a GIF preview
  --gif-start N          Preview start in seconds (default 0)
  --gif-seconds N        Preview length, 1–120 (default 20)
  --headed               Show the emulator window
  --keep-frames          Keep every source PNG after encoding
  --help                 Show this help
Requires Node 22+, Chromium and ffmpeg. EmulatorJS runtime loads from its pinned CDN.
Video/GIF are silent. Ctrl-C saves the recording so far. This is a sequence runner,
not an AI capable of beating every mission. No game RAM is modified.`;
  if(args.includes('--help')){console.log(help);return}
  const flags=new Set(['--gif','--headed','--keep-frames']);
  const values=new Set(['--rom','--output','--script','--fps','--seconds','--screenshots','--gif-start','--gif-seconds']);
  const opts={};
  for(let i=0;i<args.length;i++){
    const key=args[i];assert(!Object.hasOwn(opts,key),`Duplicate option: ${key}`);
    if(flags.has(key))opts[key]=true;
    else{assert(values.has(key),`Unknown option: ${key}`);assert(args[i+1]&&!args[i+1].startsWith('--'),`Missing value: ${key}`);opts[key]=args[++i]}
  }
  const number=(key,value,min,max)=>{const n=Number(opts[key]??value);assert(finite(n,min,max),`Invalid ${key}`);return n};
  const fps=number('--fps',12,1,30),seconds=number('--seconds',420,1,7200),interval=number('--screenshots',5,.1,3600);
  const gifStart=number('--gif-start',0,0,7200),gifSeconds=number('--gif-seconds',20,1,120);
  const rom=resolve(opts['--rom']||join(root,'build/rom/starwolf64-reverse.z64'));
  const plan=validatePlan(opts['--script']?JSON.parse(await readFile(resolve(opts['--script']),'utf8')):introPlan);
  const romBytes=await readFile(rom),meta=JSON.parse(await readFile(rom.replace(/\.z64$/,'.json'),'utf8'));
  assert(meta.campaign_symbols?.gVenomMissionPhase,'Expected a reverse-campaign ROM and its build JSON');
  assert.equal(spawnSync('ffmpeg',['-version'],{stdio:'ignore'}).status,0,'ffmpeg is required');
  const out=resolve(opts['--output']||join(root,'build/recordings',new Date().toISOString().replace(/[:.]/g,'-')));
  await mkdir(dirname(out),{recursive:true});await mkdir(out);
  await mkdir(join(out,'frames'));await mkdir(join(out,'screenshots'));
  const report={version:1,name:plan.name||'Reverse campaign sequence',rom,romSha256:createHash('sha256').update(romBytes).digest('hex'),
    startedAt:new Date().toISOString(),core:'parallel_n64',audio:false,ramWrites:false,requestedFps:fps,plan,status:'starting',steps:[],screenshots:[],frames:0};
  let browser,server,profile,stop=false,recording=false,captureTask,captureError,origin,endMs=0,latest,inputs=[],failure;
  const frames=[];let lastShot=-Infinity;
  const signal=()=>{stop=true;console.log('Stopping; saving captured media…')};
  process.once('SIGINT',signal);process.once('SIGTERM',signal);
  const elapsed=()=>performance.now()-origin;
  const check=()=>{if(captureError)throw captureError;if(stop)throw Error('Recording interrupted');if(elapsed()>seconds*1000)throw Error('Recording time limit reached')};
  try{
    profile=await mkdtemp(join(tmpdir(),'starwolf-record-'));
    const running=await startBolseServer({rom,campaign:'reverse'});server=running.server;
    browser=await connectChrome(profile,opts['--headed']);
    const {call,evaluate}=browser;
    await call('Runtime.enable');await call('Page.enable');
    await call('Emulation.setDeviceMetricsOverride',{width:640,height:480,deviceScaleFactor:1,mobile:false});
    await call('Page.navigate',{url:running.url});
    console.log('Starting local emulator:',running.url);
    let ready=false;
    for(let i=0;i<240&&!stop;i++){
      try{ready=await evaluate('!!(window.EJS_emulator?.started&&EJS_emulator.gameManager?.Module?.HEAPU8&&window.findRadioRam)')}catch{}
      if(ready)break;await sleep(500);
    }
    assert(ready,'Emulator did not start within 120 seconds; check CDN access');
    await evaluate(`(()=>{
      const style=document.createElement('style');style.textContent='html,body,main{margin:0!important;padding:0!important;width:640px!important;height:480px!important;overflow:hidden!important}h1,p{display:none!important}#game{width:640px!important;height:480px!important;min-height:0!important}';document.head.append(style);
      const gm=EJS_emulator.gameManager,original=gm.simulateInput.bind(gm),last=new Map();
      window.recordedInputs=[];window.recordingOrigin=performance.now();
      gm.simulateInput=(player,button,value)=>{const key=player+':'+button;if(last.get(key)!==value){recordedInputs.push({ms:performance.now()-recordingOrigin,player,button,value});last.set(key,value)}return original(player,button,value)};
      window.readRecordingState=()=>{
        const h=gm.Module.HEAPU8;
        if(window.recordingRam===undefined){const base=findRadioRam(h);if(base===null)return null;window.recordingRam=base}
        const d=new DataView(h.buffer,recordingRam),w=p=>d.getUint32(p&0x1fffffff,true),p=w(0x80178280)&0x1fffffff,game=w(0x80177834);
        return {game,play:w(0x80177854),frame:w(0x80177db0),level:w(0x80178234),
          playerState:game===7&&p>0&&p<0x400000?w(p+0x1c8):null,map:game===4?w(0x801cd944):null,mapInitialized:w(0x80177b40),current:game===4?w(0x801cd954):null,mission:w(0x80177b48),
          venom:w(${meta.campaign_symbols.gVenomMissionPhase}),csFrame:w(0x80177a80)};
      };
    })()`);
    origin=performance.now();recording=true;
    let screenshotQueue=Promise.resolve();
    const screenshot=label=>screenshotQueue=screenshotQueue.then(async()=>{
      if(!latest)return;
      const frame=latest;
      const file=`screenshots/${String(report.screenshots.length).padStart(4,'0')}.png`;
      await copyFile(join(out,frame.file),join(out,file));
      report.screenshots.push({ms:frame.ms,label,file,state:await evaluate('readRecordingState()')});lastShot=frame.ms;
    });
    captureTask=(async()=>{
      while(recording){
        const ms=elapsed();
        const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false,clip:{x:0,y:0,width:640,height:480,scale:1}});
        const file=`frames/${String(frames.length).padStart(6,'0')}.png`;
        await writeFile(join(out,file),Buffer.from(shot.data,'base64'));
        latest={ms,file};frames.push(latest);
        if(ms-lastShot>=interval*1000)await screenshot('Timeline');
        await sleep(Math.max(0,1000/fps-(elapsed()-ms)));
      }
    })().catch(e=>{captureError=e});
    const input=async(name,value)=>{await evaluate(`EJS_emulator.gameManager.simulateInput(0,${buttons[name]},${buttons[name]>=16?Math.round(value*32767):value>0?1:0})`)};
    const wait=async ms=>{const end=elapsed()+ms;while(elapsed()<end){check();await sleep(Math.max(0,Math.min(100,end-elapsed())))}};
    const tap=async name=>{await input(name,1);try{await wait(120)}finally{await input(name,0)}await wait(180)};
    const state=()=>evaluate('readRecordingState()');
    const until=async(predicate,timeout,act)=>{
      const end=elapsed()+timeout;let s,lastAction=-Infinity;
      while(elapsed()<end){check();s=await state();if(s&&predicate(s))return s;
        if(s&&act&&elapsed()-lastAction>1200){await act(s);lastAction=elapsed()}await wait(100)}
      throw Error('Step timed out; last game state: '+JSON.stringify(s));
    };
    while(!latest){check();await sleep(20)}
    report.status='running';
    for(const [i,step] of plan.steps.entries()){
      check();const event={index:i,label:step.label||step.screenshot||Object.keys(step)[0],startMs:elapsed()};report.steps.push(event);
      console.log(`Step ${i+1}/${plan.steps.length}: ${event.label}`);
      if(step.navigate){
        await until(s=>step.navigate==='map'?s.game===4&&s.mapInitialized===2:s.game===7&&s.play===2&&s.playerState===3,step.timeoutMs??180000,async s=>{
          if(s.game===2)await tap('start');
          else if(s.game===3)await tap('fire');
          else if(step.navigate==='flight'&&s.game===4)await tap(s.map===0?'start':'fire');
          else if(step.navigate==='flight'&&step.skipIntro&&s.game===7&&s.playerState===2)await tap('start');
        });
      }else if(step.hold){
        try{for(const [name,value] of Object.entries(step.hold))await input(name,value);await wait(step.durationMs)}
        finally{for(const name of Object.keys(step.hold))await input(name,0)}
      }else if(step.waitMs!==undefined)await wait(step.waitMs);
      else if(step.waitFor)await until(s=>Object.entries(step.waitFor).every(([key,value])=>s[key]===value),step.timeoutMs??30000);
      else if(step.screenshot!==undefined)await screenshot(step.screenshot);
      event.endMs=elapsed();event.state=await state();
    }
    report.status='completed';
  }catch(error){failure=error;report.status=stop?'interrupted':'failed';report.error=String(error);console.error(report.error)}
  finally{
    recording=false;if(captureTask)await captureTask;
    endMs=origin===undefined?0:elapsed();
    if(captureError&&!failure){failure=captureError;report.status='failed';report.error=String(captureError)}
    if(browser){try{inputs=await browser.evaluate('window.recordedInputs||[]')}catch{}await browser.close()}
    if(server)await new Promise(r=>server.close(r));
    if(profile)await rm(profile,{recursive:true,force:true});
    process.removeListener('SIGINT',signal);process.removeListener('SIGTERM',signal);
  }
  report.frames=frames.length;report.durationSeconds=endMs/1000;
  await writeFile(join(out,'inputs.json'),JSON.stringify(inputs,null,2)+'\n');
  await writeFile(join(out,'plan.json'),JSON.stringify(plan,null,2)+'\n');
  await writeFile(join(out,'manifest.json'),JSON.stringify(report,null,2)+'\n');
  if(frames.length){
    try{
      await writeFile(join(out,'frames.ffconcat'),frameList(frames,endMs));
      console.log(`Encoding ${frames.length} frames…`);
      await command('ffmpeg',['-hide_banner','-loglevel','error','-nostdin','-f','concat','-safe','0','-i','frames.ffconcat',
        '-an','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-r',String(fps),'-fps_mode','cfr','-movflags','+faststart','playthrough.mp4'],{cwd:out});
      report.video='playthrough.mp4';
      if(opts['--gif']){
        assert(gifStart<report.durationSeconds,'--gif-start is past the end of the recording');
        await command('ffmpeg',['-hide_banner','-loglevel','error','-nostdin','-ss',String(gifStart),'-t',String(gifSeconds),'-i','playthrough.mp4',
          '-filter_complex','fps=10,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse','-loop','0','preview.gif'],{cwd:out});
        report.gif='preview.gif';
      }
      if(!opts['--keep-frames']){await rm(join(out,'frames'),{recursive:true});await rm(join(out,'frames.ffconcat'))}
    }catch(error){failure??=error;report.status='failed';report.error=String(error);console.error(report.error)}
  }
  await writeFile(join(out,'manifest.json'),JSON.stringify(report,null,2)+'\n');
  await writeFile(join(out,'index.html'),gallery(report));
  console.log('Playback:',join(out,'index.html'));
  if(failure)process.exitCode=stop?130:1;
  return report;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main().catch(e=>{console.error(e.message);process.exitCode=1});
