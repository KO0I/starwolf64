import {createServer} from 'node:http';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {mkdir, mkdtemp, readFile, writeFile} from 'node:fs/promises';
import {resolve, join} from 'node:path';

const args=process.argv.slice(2), option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
const rom=resolve(option('--rom','build/intro-cards/preview.z64'));
const output=resolve(option('--output','build/intro-cards/rom-check'));
const core=option('--core','mupen64plus_next');
await mkdir(output,{recursive:true});
const frameAddress=JSON.parse(await readFile(new URL('../assets/intro/rom-payload.json',import.meta.url))).frame_address;
const romBytes=await readFile(rom), ramModule=await readFile(new URL('../browser/crew-chatter.mjs',import.meta.url));
const html=`<!doctype html><meta charset="utf-8"><title>Intro card verification</title><div id="game"></div><script>
window.EJS_player='#game';window.EJS_core=${JSON.stringify(core)};window.EJS_gameUrl='/game.z64';
window.EJS_gameName='Intro card verification';window.EJS_pathtodata='https://cdn.emulatorjs.org/4.2.3/data/';
window.EJS_disableLocalStorage=true;window.EJS_defaultOptions={'parallel-n64-disable_expmem':'disabled'};window.EJS_startOnLoaded=true;window.EJS_threads=${!args.includes('--no-threads')};window.EJS_volume=.8;window.EJS_defaultControls={0:{},1:{},2:{},3:{}};
</script><script type="module">import {findRadioRam} from '/ram.mjs';window.findVoiceRam=findRadioRam;</script><script src="https://cdn.emulatorjs.org/4.2.3/data/loader.js"></script>`;
const server=createServer((request,response)=>{
  response.setHeader('Cross-Origin-Opener-Policy','same-origin');
  response.setHeader('Cross-Origin-Embedder-Policy','require-corp');
  response.setHeader('Cache-Control','no-store');
  const route=new URL(request.url,'http://localhost').pathname;
  const file=route==='/'?[html,'text/html']:route==='/game.z64'?[romBytes,'application/octet-stream']:route==='/ram.mjs'?[ramModule,'text/javascript']:null;
  if(!file){response.writeHead(404);response.end();return;}
  response.setHeader('Content-Type',file[1]);response.end(file[0]);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const url='http://127.0.0.1:'+server.address().port;
const profile=await mkdtemp(join(output,'chrome-'));
const chrome=spawn('/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ws;
const report={check:'intro-cards',surface:'rom',campaign:'reverse',rom,core,
  fixture:'Read-only startup frame observations and rendered screenshots',ram_writes:false,
  rom_sha256:createHash('sha256').update(romBytes).digest('hex'),cases:[]};
try{
  let port;
  for(let i=0;i<100;i++){try{port=Number((await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0]);break;}catch{}await sleep(100);}
  if(!port)throw Error('Chromium did not start');
  const targets=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});
  let sequence=0;const pending=new Map();
  ws.onmessage=event=>{const message=JSON.parse(event.data);if(!message.id)return;const task=pending.get(message.id);if(!task)return;pending.delete(message.id);clearTimeout(task.timer);message.error?task.reject(Error(JSON.stringify(message.error))):task.resolve(message.result);};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method));},30000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});
  const evaluate=async expression=>{const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));return result.result.value;};
  await call('Runtime.enable');await call('Page.navigate',{url});
  let ready=false;
  for(let i=0;i<180;i++){
    try{ready=await evaluate('!!(window.EJS_emulator?.started&&EJS_emulator.gameManager?.Module?.HEAPU8&&window.findVoiceRam)');}catch{}
    if(ready)break;
    if(i%30===0)console.log('Waiting for ROM boot',core,i);
    await sleep(500);
  }
  if(!ready)throw Error('Emulator failed to boot: '+await evaluate('document.body.innerText'));

  await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:960,height:760,deviceScaleFactor:1,mobile:false});
  if(args.includes('--audio')) await evaluate(`(()=>{
    window.introAudioBlocks=[];
    const start=AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start=function(...args){
      const h=EJS_emulator.gameManager.Module.HEAPU8;
      const base=window.introAudioBase??(window.introAudioBase=findVoiceRam(h));
      if(base!==null&&this.buffer){
        const v=new DataView(h.buffer,base),game=v.getInt32(0x177834,true),frame=v.getInt32(${frameAddress},true);
        if(game===105)introAudioBlocks.push({frame,rate:this.buffer.sampleRate,samples:Array.from(this.buffer.getChannelData(0))});
      }
      return start.apply(this,args);
    };
  })()`);
  const chipFrame=360, chirpFrame=367, titleFrame=420;
  const stages=[[0,'disclaimer'],[180,'dedication'],[330,'credit-heading'],[chipFrame,'chip'],[chirpFrame,'chip-chirp']];
  const seen = new Set();
  for(let i=0;i<360;i++) {
    const state=await evaluate(`(()=>{const h=EJS_emulator.gameManager.Module.HEAPU8,b=findVoiceRam(h);if(b===null)return null;const v=new DataView(h.buffer,b);return {game:v.getInt32(0x177834,true),frame:v.getInt32(${frameAddress},true),audioHook:v.getUint32(0x1e0b0,true)};})()`);
    if(state?.game===105 && state.frame>=0 && state.frame<titleFrame) {
      const [start,label]=stages.findLast(([first])=>state.frame>=first);
      if(!seen.has(label)&&state.frame>=start+2) {
        const shot=await call('Page.captureScreenshot',{format:'png'});
        await writeFile(join(output,label+'.png'),Buffer.from(shot.data,'base64'));
        seen.add(label);report.cases.push({label,...state});console.log(label,state);
      }
    }
    if(state?.game===2&&seen.size===stages.length) {
      if(state.audioHook!==0x0c009428)throw Error('Audio hook was not restored');
      console.log('PASS normal title scene after all three cards',state);
      report.cards=[...seen];report.titleReached=true;
      await writeFile(join(output,'verification.json'),JSON.stringify(report,null,2));
      break;
    }
    await sleep(100);
  }
  if(args.includes('--audio')) {
    const blocks=await evaluate('introAudioBlocks');
    await writeFile(join(output,'audio-blocks.json'),JSON.stringify(blocks));
    const peak=(start,end)=>Math.max(0,...blocks.filter(b=>b.frame>=start&&b.frame<end).map(b=>b.samples.reduce((p,v)=>Math.max(p,Math.abs(v)),0)));
    report.audio={before:peak(30,chipFrame),chip:peak(chipFrame,chirpFrame),chirp:peak(chirpFrame,titleFrame)};
    if(report.audio.chip<.01||report.audio.chirp<.01)throw Error('Missing cue audio: '+JSON.stringify(report.audio));
    await writeFile(join(output,'verification.json'),JSON.stringify(report,null,2));
    console.log('PASS audio from emulator output buffers',report.audio);
  }
  if(seen.size!==stages.length||!report.titleReached)throw Error('Incomplete intro sequence: '+JSON.stringify([...seen]));
}finally{
  ws?.close();chrome.kill('SIGTERM');await new Promise(resolve=>server.close(resolve));
}
