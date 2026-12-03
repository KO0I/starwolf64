// Prove the BYOROM gate and render every clip from real browser-extracted assets.
import {spawn} from 'node:child_process';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {resolve,extname} from 'node:path';
import {createServer} from 'node:http';
const root=resolve('build/wasm/sfx-site');
const output=resolve('build/wasm/sfx-site-check');
const report=JSON.parse(await readFile(resolve(root,'site.json'),'utf8'));
const catalog=JSON.parse(await readFile(resolve(root,'sound-effects.json'),'utf8'));
const work=output;
await mkdir(work,{recursive:true});
const types={'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript','.wasm':'application/wasm','.json':'application/json'};
const server=createServer(async(req,res)=>{
  res.setHeader('Cross-Origin-Opener-Policy','same-origin');res.setHeader('Cross-Origin-Embedder-Policy','require-corp');
  const relative=decodeURIComponent(new URL(req.url,'http://localhost').pathname).replace(/^\//,'')||'index.html';
  if(!Object.hasOwn(report.files,relative)&&!['site.json','prepared-assets.json'].includes(relative)){res.writeHead(404).end();return;}
  try {const bytes=await readFile(resolve(root,relative));res.writeHead(200,{'Content-Type':types[extname(relative)]||'application/octet-stream'}).end(bytes);}catch{res.writeHead(404).end();}
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const chrome = spawn('/usr/bin/chromium', [
  '--headless', '--no-sandbox', '--disable-dev-shm-usage', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required',
  '--remote-debugging-port=9247', '--user-data-dir='+resolve(work,'profile'), 'about:blank'
], {stdio:'ignore'});
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const assert = (condition, message) => {if (!condition) throw Error(message);};
let ws;
try {
  let page;
  for (let i=0;i<80;i++) {
    try {page=(await (await fetch('http://127.0.0.1:9247/json/list')).json()).find(page=>page.type==='page');} catch {}
    if (page) break;
    await sleep(100);
  }
  assert(page, 'Chromium did not start');
  ws=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
  let serial=0;
  const requests=new Map();
  const errors=[];
  ws.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.method==='Runtime.exceptionThrown') errors.push(message.params.exceptionDetails);
    if(!message.id)return;
    const request=requests.get(message.id);requests.delete(message.id);
    if(!request)return;
    clearTimeout(request.timer);
    message.error?request.reject(Error(JSON.stringify(message.error))):request.resolve(message.result);
  };
  const call=(method,params={})=>new Promise((resolve,reject)=>{
    const id=++serial;
    const timer=setTimeout(()=>{requests.delete(id);reject(Error('Timed out: '+method));},20000);
    requests.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));
  });
  const value=async expression=>{
    const result=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(result.exceptionDetails)throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const wait=async(expression,label)=>{
    for(let i=0;i<600;i++){if(await value(expression))return;await sleep(100);}
    throw Error('Timed out: '+label);
  };
  const click=async selector=>{
    const point=await value('(()=>{const e=document.querySelector('+JSON.stringify(selector)+');e.scrollIntoView({block:"center"});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2};})()');
    await call('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...point});
    await call('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...point});
  };
  await call('Runtime.enable');await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:900,deviceScaleFactor:1,mobile:false});

  const requested=new Set();
  await call('Network.enable');
  const originalOnMessage=ws.onmessage;
  ws.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.method==='Network.requestWillBeSent')requested.add(message.params.request.url);
    originalOnMessage(event);
  };
  const base=process.argv.includes('--url')?process.argv[process.argv.indexOf('--url')+1]:'http://127.0.0.1:'+server.address().port+'/';
  const waitPhase=async phase=>{
    for(let i=0;i<2400;i++){
      const state=await value('window.STARWOLF_PREPARATION');
      if(state?.phase===phase)return;
      if(state?.phase==='error'&&phase!=='error')throw Error(await value('document.querySelector("#error").textContent'));
      await sleep(100);
    }
    throw Error('ROM preparation timed out');
  };
  await call('Page.navigate',{url:base+'sound-effects.html?unlocked=1'});
  await wait('document.readyState==="complete" && !!document.querySelector("#rom-required")','direct player');
  assert(await value('!document.querySelector("#rom-required").hidden && document.querySelector("#playlist-controls").hidden'),'Direct URL bypassed ROM requirement');
  for(const path of ['WAV/01-cursor.wav','Starship-sound-effects.zip']) {
    const response=await fetch(base+path);
    assert(response.status===404,'Hosted audio bypass: '+path);
  }
  await call('Page.navigate',{url:base});
  await waitPhase('selecting');
  assert(await value('document.querySelector("#sound-effects").disabled'),'Sound effects enabled before ROM');
  await value('document.querySelector("#sound-effects").click()');
  assert(await value('!document.querySelector("#sound-effects-player")'),'Programmatic click bypassed ROM gate');
  const rom=resolve('Star Fox 64 (U) (V1.1) [!].z64');
  const invalid=resolve(work,'wrong-hash.z64');
  const bytes=await readFile(rom);bytes[bytes.length-1]^=1;await writeFile(invalid,bytes);
  const setRom=async path=>{
    const tree=await call('DOM.getDocument');
    const input=await call('DOM.querySelector',{nodeId:tree.root.nodeId,selector:'#rom'});
    await call('DOM.setFileInputFiles',{nodeId:input.nodeId,files:[path]});
  };
  await setRom(invalid);await waitPhase('error');
  assert(await value('document.querySelector("#sound-effects").disabled && !document.querySelector("#sound-effects-player")'),'Wrong ROM unlocked sounds');
  await setRom(rom);await waitPhase('ready');
  assert(await value('!document.querySelector("#sound-effects").disabled'),'Valid extraction did not unlock sounds');
  await click('#sound-effects');
  for(let i=0;i<2400;i++) {
    const state=await value('window.STARWOLF_SFX');
    if(state.phase==='ready')break;
    if(state.phase==='error')throw Error(state.message);
    if(i%100===0)console.log(await value('document.querySelector("#sfx-status").textContent'));
    await sleep(100);
    if(i===2399)throw Error('Sound rendering timed out');
  }
  const count=await value('window.STARWOLF_SFX.tracks');
  assert(count===catalog.length,'Missing rendered sounds');
  const frame='document.querySelector("#sound-effects-player").contentWindow';
  const all=await value('Promise.all([...'+frame+'.document.querySelectorAll(".track")].map(button=>{'+
    'const a=button.parentElement.querySelector("a");if(!a.href.startsWith("blob:"))throw Error("Nonlocal audio");'+
    'return new Promise((resolve,reject)=>{const p=new Audio(a.href);p.onloadedmetadata=()=>resolve(p.duration);p.onerror=reject;});}))');
  assert(all.length===count&&all.every(n=>n>0),'Generated audio failed browser decoding');
  await value(frame+'.document.querySelector("#play-all").click()');
  await wait(frame+'.document.querySelector("#now-symbol").textContent==="NA_SE_DECIDE"','automatic sound advance');
  await value(frame+'.document.querySelector("#player").pause()');
  const bundle=await value('(async()=>{const bytes=new Uint8Array(await(await fetch('+frame+'.document.querySelector("#download-clips").href)).arrayBuffer());let result="";for(let i=0;i<bytes.length;i+=8192)result+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(result);})()');
  await writeFile(resolve(work,'browser-generated-sounds.zip'),Buffer.from(bundle,'base64'));
  const shot=await call('Page.captureScreenshot',{format:'png'});
  await writeFile(resolve(work,'ready.png'),Buffer.from(shot.data,'base64'));
  assert([...requested].every(url=>!/^https?:.*\.(wav|mp3|flac|o2r|z64|zip)(?:$|\?)/i.test(url)),'Audio or ROM was fetched from server');
  await setRom(invalid);await waitPhase('error');
  assert(await value('document.querySelector("#sound-effects").disabled && !document.querySelector("#sound-effects-player") && window.STARWOLF_SFX.phase==="locked"'),'Failed replacement ROM retained sound access');
  assert(!errors.length,'Browser errors: '+JSON.stringify(errors));
  console.log(JSON.stringify({rom_gate:true,wrong_hash_rejected:true,direct_url_locked:true,no_hosted_audio:true,locally_rendered_clips:count,browser_decodes_all:true,automatic_advance:true,rom_replacement_relocks:true}));

} finally {ws?.close();chrome.kill();server.close();}
