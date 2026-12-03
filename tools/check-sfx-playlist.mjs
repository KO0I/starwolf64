// Exercise the generated listening page, including local-file audio playback.
import {spawn} from 'node:child_process';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const output = resolve(process.argv[2] || 'exports/starship-sfx');
const report = JSON.parse(await readFile(resolve(output, 'manifest.json'), 'utf8'));
const work = resolve(output, 'work/browser-check');
await mkdir(work, {recursive:true});
const chrome = spawn('/usr/bin/chromium', [
  '--headless', '--no-sandbox', '--disable-dev-shm-usage',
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
    for(let i=0;i<100;i++){if(await value(expression))return;await sleep(100);}
    throw Error('Timed out: '+label);
  };
  const click=async selector=>{
    const point=await value('(()=>{const e=document.querySelector('+JSON.stringify(selector)+');e.scrollIntoView({block:"center"});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2};})()');
    await call('Input.dispatchMouseEvent',{type:'mousePressed',button:'left',clickCount:1,...point});
    await call('Input.dispatchMouseEvent',{type:'mouseReleased',button:'left',clickCount:1,...point});
  };
  await call('Runtime.enable');await call('Page.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1100,height:900,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:pathToFileURL(resolve(output,'index.html')).href});
  await wait('document.readyState==="complete" && document.querySelectorAll(".track").length>0','playlist load');
  assert(await value('document.querySelectorAll(".track").length')===report.tracks.length,'Missing track rows');
  const metadata=await value('Promise.all(tracks.map(track=>new Promise((resolve,reject)=>{const a=new Audio();a.preload="metadata";a.onloadedmetadata=()=>resolve({symbol:track.symbol,seconds:a.duration});a.onerror=()=>reject(Error(track.symbol));a.src=track.file;})))');
  for(let i=0;i<metadata.length;i++)assert(Math.abs(metadata[i].seconds-report.tracks[i].frames/32000)<.001,'Audio metadata mismatch: '+metadata[i].symbol);
  await click('#play-all');
  await wait('!player.paused && player.currentTime>0','Play all audio');
  await wait('document.querySelector("#now-symbol").textContent==="NA_SE_DECIDE"','automatic next track');
  await click('#next');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_CANCEL','Next selected wrong track');
  await click('#previous');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_DECIDE','Previous selected wrong track');
  await value('search.value="cursor";search.dispatchEvent(new Event("input"))');
  assert(await value('document.querySelectorAll(".track").length')===2,'Cursor search');
  assert(await value('player.paused && queue.length===0'),'Filtering must pause and clear queue');
  await click('.track:last-of-type');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_CURSOR','First search result');
  await click('#next');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_ARWING_CURSOR','Filtered Next');
  assert(await value('document.querySelector(".track[aria-current=true]").dataset.index')==='3','Selected row must use original track index');
  await wait('player.ended && player.paused','filtered playlist stops at last track');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_ARWING_CURSOR','Playlist wrapped unexpectedly');
  await value('search.value="";category.value="Map and results";category.dispatchEvent(new Event("change"))');
  assert(await value('document.querySelectorAll(".track").length')===report.tracks.filter(t=>t.category==='Map and results').length,'Category filtering');
  await click('#play-all');
  await wait('!player.paused','filtered playback');
  assert(await value('document.querySelector("#now-symbol").textContent')==='NA_SE_MAP_WINDOW_OPEN','Filtered Play all');
  await value('search.value="zzzz-no-match";search.dispatchEvent(new Event("input"))');
  assert(await value('!document.querySelector("#empty").hidden && document.querySelector("#play-all").disabled'),'Empty search state');
  await value('search.value="";category.value="";category.dispatchEvent(new Event("change"))');
  const desktop=await call('Page.captureScreenshot',{format:'png'});
  await writeFile(resolve(work,'desktop.png'),Buffer.from(desktop.data,'base64'));
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert(await value('document.documentElement.scrollWidth<=window.innerWidth'),'Mobile horizontal overflow');
  const mobile=await call('Page.captureScreenshot',{format:'png'});
  await writeFile(resolve(work,'mobile.png'),Buffer.from(mobile.data,'base64'));
  assert(!errors.length,'Browser exceptions: '+JSON.stringify(errors));
  const proof={tracks:metadata.length,local_file_audio:true,play_all:true,automatic_advance:true,next_previous:true,filtered_queue:true,last_track_stops:true,category_filter:true,empty_state:true,mobile_no_overflow:true,browser_exceptions:0};
  await writeFile(resolve(work,'verification.json'),JSON.stringify(proof,null,2)+'\n');
  console.log(JSON.stringify(proof,null,2));
} finally {
  ws?.close();
  chrome.kill();
}
