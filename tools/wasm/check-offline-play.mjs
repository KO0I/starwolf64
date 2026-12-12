#!/usr/bin/env node
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {extname,join,resolve,sep} from 'node:path';

const option = name => process.argv[process.argv.indexOf(name)+1];
assert(process.argv.includes('--site')&&process.argv.includes('--rom'),
  'Usage: node tools/wasm/check-offline-play.mjs --site SITE --rom ROM [--output DIR]');
const site = resolve(option('--site'));
const rom = resolve(option('--rom'));
const output = resolve(process.argv.includes('--output')?option('--output'):'build/wasm/offline-check');
const sleep = ms => new Promise(done=>setTimeout(done,ms));
const report = {status:'failed',requests:[],checks:[],errors:[]};
const types = {'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript',
  '.json':'application/json','.wasm':'application/wasm','.png':'image/png','.jpg':'image/jpeg'};
const server = createServer(async (request,response)=>{
  report.requests.push({method:request.method,url:request.url});
  try {
    const {pathname} = new URL(request.url,'http://localhost');
    assert(pathname.startsWith('/release/'));
    const file = resolve(site,decodeURIComponent(pathname.slice('/release/'.length))||'index.html');
    assert(file.startsWith(site+sep));
    const bytes = await readFile(file);
    response.writeHead(200,{'Content-Type':types[extname(file)]||'application/octet-stream','Cache-Control':'no-store'});
    response.end(bytes);
  } catch {
    response.writeHead(404).end();
  }
});

await mkdir(output,{recursive:true});
await new Promise((done,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',done);});
const url = `http://starwolf-test.localhost:${server.address().port}/release/`;
report.url=url;
const profile = await mkdtemp(join(output,'chrome-'));
let chrome, ws, call, page;
async function openBrowser() {
  chrome = spawn('/usr/bin/chromium',['--headless','--no-sandbox','--disable-dev-shm-usage',
    '--use-angle=swiftshader','--enable-unsafe-swiftshader','--remote-debugging-port=0',
    '--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
  const debugUrl = await new Promise((done,reject)=>{
    const timeout=setTimeout(()=>reject(Error('Chromium startup timed out')),15000);
    chrome.stderr.on('data',data=>{
      const matched=data.toString().match(/DevTools listening on (ws:\/\/\S+)/);
      if(matched){clearTimeout(timeout);done(matched[1]);}
    });
    chrome.once('error',error=>{clearTimeout(timeout);reject(error);});
    chrome.once('exit',code=>{clearTimeout(timeout);reject(Error('Chromium exited: '+code));});
  });
  const targets = await (await fetch('http://'+new URL(debugUrl).host+'/json/list')).json();
  ws = new WebSocket(targets.find(target=>target.type==='page').webSocketDebuggerUrl);
  await new Promise((done,reject)=>{ws.onopen=done;ws.onerror=reject;});
  let id=0;
  const pending=new Map();
  ws.onmessage=event=>{
    const message=JSON.parse(event.data);
    if(message.method==='Runtime.exceptionThrown')report.errors.push(message.params.exceptionDetails.text);
    const handler=pending.get(message.id);
    if(!handler)return;
    pending.delete(message.id);clearTimeout(handler.timeout);
    if(message.error)handler.reject(Error(message.error.message));
    else handler.done(message.result);
  };
  call=(method,params={})=>new Promise((done,reject)=>{
    const token=++id;
    const timeout=setTimeout(()=>{pending.delete(token);reject(Error('CDP timed out: '+method));},30000);
    pending.set(token,{done,reject,timeout});ws.send(JSON.stringify({id:token,method,params}));
  });
  await call('Page.enable');
  await call('Runtime.enable');
  await call('Network.enable');
  await call('Network.setCacheDisabled',{cacheDisabled:true});
  await call('Emulation.setDeviceMetricsOverride',{width:420,height:900,deviceScaleFactor:3,mobile:true});
  await call('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:5});
  await call('Page.addScriptToEvaluateOnNewDocument',{source:`
    window.testPad=null;
    Object.defineProperty(navigator,'getGamepads',{value:()=>window.testPad?[window.testPad]:[]});
  `});
  page=async expression=>{
    const result=await call('Runtime.evaluate',{expression,returnByValue:true,userGesture:true,awaitPromise:true});
    if(result.exceptionDetails)throw Error(result.exceptionDetails.exception?.description||result.exceptionDetails.text);
    return result.result.value;
  };
}

async function closeBrowser() {
  if(chrome&&chrome.exitCode===null&&chrome.signalCode===null) {
    const stopped=new Promise(done=>chrome.once('exit',done));
    const timeout=setTimeout(()=>chrome.kill('SIGKILL'),5000);
    if(ws?.readyState===WebSocket.OPEN) ws.send(JSON.stringify({id:0,method:'Browser.close'}));
    else chrome.kill();
    await stopped;
    clearTimeout(timeout);
  }
  ws?.close();ws=null;
}

async function wait(label,expression,accept=Boolean,limit=90000) {
  const deadline=Date.now()+limit;
  let last;
  while(Date.now()<deadline) {
    try {last=await page(expression);} catch(error) {
      if(!/context|navigat/i.test(error.message))throw error;
    }
    if(accept(last)){report.checks.push(label);console.log(label);return last;}
    const error=await page('document.querySelector("#error")?.hidden ? "" : document.querySelector("#error")?.textContent').catch(()=>null);
    if(error)throw Error(label+' — '+error);
    await sleep(100);
  }
  throw Error(label+' timed out with '+JSON.stringify(last));
}
const game = 'document.querySelector("#game")?.contentWindow';
const phase = 'window.STARWOLF_PREPARATION?.phase';
const click = id => page(`document.getElementById(${JSON.stringify(id)}).click()`);

async function checkVisibleFrame(preset,width,height) {
  await wait(preset+' draws game pixels in the upper-right quarter',`(() => {
    const canvas=${game}.Module.canvas;
    const ctx=new OffscreenCanvas(64,48).getContext('2d');
    ctx.drawImage(canvas,0,0,64,48);
    const pixels=ctx.getImageData(32,0,32,24).data;
    let lit=0;
    for(let i=0;i<pixels.length;i+=4) {
      if(Math.max(pixels[i],pixels[i+1],pixels[i+2])>48) lit++;
    }
    return lit;
  })()`,lit=>lit>=8,30000);
  assert.deepEqual(await page(`[${game}.Module.canvas.width,${game}.Module.canvas.height]`),[width,height]);
}

try {
  await openBrowser();
  await call('Page.navigate',{url});
  await wait('Service worker isolates the static host',`crossOriginIsolated && ${phase}==='selecting'`);
  const {root}=await call('DOM.getDocument');
  const {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'#rom'});
  await call('DOM.setFileInputFiles',{nodeId,files:[rom]});
  await wait('Base ROM prepared',phase,value=>value==='ready');
  assert.equal(await page('document.getElementById("render-resolution").value'),'standard');
  await page(`(() => {
    const resolution=document.getElementById('render-resolution');
    resolution.value='reduced'; resolution.dispatchEvent(new Event('change'));
  })()`);
  assert.equal(await page('localStorage.getItem("starwolf-render-resolution")'),'reduced');
  assert(await page('document.querySelector("#save-offline")?.disabled===false'),'Save for offline is unavailable');
  await click('save-offline');
  await wait('Prepared assets and players saved locally','document.querySelector("#offline-status").textContent',
    message=>message.startsWith('Saved on this device'));
  assert(report.requests.every(request=>request.method==='GET'||request.method==='HEAD'),'Unexpected upload request');

  await closeBrowser();
  server.closeAllConnections();
  await new Promise(done=>server.close(done));
  await openBrowser();
  await call('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await call('Page.navigate',{url});
  await wait('Cold offline reopen restores the game without a ROM picker action',phase,value=>value==='ready');
  assert(await page('crossOriginIsolated && document.querySelector("#rom").files.length===0'));
  assert.equal(await page('document.getElementById("render-resolution").value'),'reduced');
  await click('play');
  await wait('WASM title starts offline',`${game}?.STARSHIP_GAME_STATE`,state=>state?.gameState===2&&state.frames>=40);
  await wait('Reduced resolution renders the game at 320 by 240',`${game}.STARSHIP_GAME_STATE`,
    state=>state?.renderWidth===320&&state.renderHeight===240,10000);
  const interpolationTarget=`JSON.parse(${game}.Module.FS.readFile('/starship.cfg.json',{encoding:'utf8'})).CVars.gInterpolationFPS`;
  assert.equal(await page(interpolationTarget),20);
  await checkVisibleFrame('Performance',320,240);

  const touchDown=async selector=>{
    const point=await page(`(() => {
      const frame=document.querySelector('#game');
      const control=frame.contentDocument.querySelector(${JSON.stringify(selector)});
      control.scrollIntoView({block:'nearest'});
      const outer=frame.getBoundingClientRect(), box=control.getBoundingClientRect();
      return {x:outer.left+box.left+box.width/2,y:outer.top+box.top+box.height/2};
    })()`);
    await call('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{...point,id:1}]});
  };
  const touchUp=()=>call('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
  await touchDown('#canvas');
  await touchUp();
  await wait('Tapping the game activates the controller capture surface',
    `(() => {const d=${game}.document;return {active:d.activeElement.id,focused:d.hasFocus()};})()`,
    state=>state?.active==='canvas'&&state.focused,10000);
  const key = type => `(() => { const w=${game}; return !w.document.querySelector('#canvas').dispatchEvent(
    new w.KeyboardEvent('${type}',{code:'Unidentified',key:'ArrowRight',bubbles:true,cancelable:true})); })()`;
  assert.equal(await page(key('keydown')),true,'Gameplay navigation key was delivered to the page');
  await wait('A key-reporting controller can reach the game',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>!!(buttons&0x0001));
  await page(key('keyup'));
  const trigger='[data-button="0x2000"]';
  await touchDown(trigger);
  await wait('Touch trigger works before a gamepad connects',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0x2000);
  await page(`(${game}).testPad={id:'Standard gamepad fixture',index:0,timestamp:1,connected:true,mapping:'standard',axes:[.85,-.85,0,0],
    buttons:Array.from({length:17},(_,i)=>({pressed:[0,2,15].includes(i),value:0}))}`);
  await wait('Standard gamepad buttons and stick reach the native engine',`${game}.STARSHIP_GAME_STATE`,
    state=>(state?.buttons&0xc100)===0xc100&&state.stickX>10&&state.stickY>10);
  assert.equal(await page(`${game}.STARSHIP_GAME_STATE.buttons`),0xc100,'Gamepad takeover left the touch trigger held');
  await touchUp();
  assert.equal(await page(key('keydown')),true,'Controller duplicate navigation escaped capture');
  const space = type=>`(() => { const w=${game}; return !w.document.querySelector('#canvas').dispatchEvent(
    new w.KeyboardEvent('${type}',{code:'Space',key:' ',bubbles:true,cancelable:true})); })()`;
  assert.equal(await page(space('keydown')),true,'Controller duplicate activation escaped capture');
  const pressedAt=await page(`${game}.STARSHIP_GAME_STATE.frames`);
  await wait('Keyboard duplicates stay out of the C and Start buttons',`${game}.STARSHIP_GAME_STATE`,
    state=>state?.frames>pressedAt+4&&state.buttons===0xc100,10000);
  await page(key('keyup'));
  await page(space('keyup'));
  await page(`(() => {
    const w=${game};
    w.testPad.buttons.forEach(button=>button.pressed=false);
    w.testPad.axes.fill(0);
    w.extraPadWrites=0;
    w.screenTouches=0;
    w.Module.canvas.addEventListener('pointerdown',()=>w.screenTouches++);
    const send=w.Module._Wasm_SetExtraController;
    w.Module._Wasm_SetExtraController=(...args)=>{w.extraPadWrites++;return send(...args);};
  })()`);
  const idle=await wait('Releasing physical buttons and stick reaches neutral',`${game}.STARSHIP_GAME_STATE`,
    state=>state.buttons===0&&state.stickX===0&&state.stickY===0);
  await wait('Game frames advance with the captured controller idle',`${game}.STARSHIP_GAME_STATE.frames`,frames=>frames>=idle.frames+40);
  assert.equal(await page(`${game}.extraPadWrites`),0,'Idle frames resent unchanged controller slots');
  await touchDown('#canvas');
  await touchUp();
  assert.equal(await page(`${game}.screenTouches`),0,'The captured game canvas still received screen input');
  await touchDown(trigger);
  await wait('Touching the inactive deck leaves the idle pad neutral',`${game}.STARSHIP_GAME_STATE`,
    state=>state.frames>=idle.frames+60&&state.buttons===0);
  await touchUp();
  await page(`(${game}).testPad.buttons[0].pressed=true`);
  await wait('A button works again after idling',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0x8000);
  await page('document.getElementById("change-rom").focus()');
  await wait('Leaving the game releases held inputs',`${game}.STARSHIP_GAME_STATE`,
    state=>state?.buttons===0&&state.stickX===0&&state.stickY===0);
  assert.equal(await page(key('keydown')),false,'Unfocused game consumed a page key');
  await touchDown('#canvas');
  await touchUp();
  await wait('Tapping the screen recaptures the attached controller',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0x8000);
  await page(`(${game}).testPad=null`);
  await wait('Disconnecting releases the physical input',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0);
  await touchDown(trigger);
  await wait('Touch trigger works after disconnect',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0x2000);
  await touchUp();

  await click('change-rom');
  await wait('Offline launcher reopens from the toolbar',phase,value=>value==='ready');
  await page(`(() => { const campaign=document.querySelector('#campaign');
    campaign.value='reverse'; campaign.dispatchEvent(new Event('change')); })()`);
  await wait('Reverse uses Starship offline',`${phase}==='ready' && ${game}?.location.pathname.endsWith('/runtime/Starship.html')`);
  for (const [id,value] of [['players','2'],['lead-input','keys']]) {
    await page(`(() => {const select=document.getElementById('${id}');
      select.value='${value}';select.dispatchEvent(new Event('change'));})()`);
    await wait('Co-op setting '+id+' applied',phase,phase=>phase==='ready');
  }
  assert(!(await page('document.getElementById("render-resolution-control").hidden')));
  await page(`(() => {
    const resolution=document.getElementById('render-resolution');
    resolution.value='balanced'; resolution.dispatchEvent(new Event('change'));
  })()`);
  await click('play');
  await wait('Reverse Starship advances offline',`${game}?.STARSHIP_GAME_STATE?.frames > 40`);
  await wait('Balanced renders the game at 480 by 360',`${game}.STARSHIP_GAME_STATE`,
    state=>state?.renderWidth===480&&state.renderHeight===360,10000);
  assert.equal(await page(interpolationTarget),30);
  await call('Emulation.setDeviceMetricsOverride',{width:900,height:420,deviceScaleFactor:3,mobile:true});
  await checkVisibleFrame('Balanced after rotation',480,360);
  await call('Emulation.setDeviceMetricsOverride',{width:420,height:900,deviceScaleFactor:3,mobile:true});
  await page(`(() => {
    const w=${game},send=w.Module._Wasm_SetExtraController;
    w.extraPadReports=[];
    w.Module._Wasm_SetExtraController=(...args)=>{w.extraPadReports.push(args);return send(...args);};
    w.testPad={index:0,connected:true,mapping:'standard',axes:[],buttons:[]};
  })()`);
  await wait('An idle second player reports connected',`${game}.extraPadReports.length`);
  await touchDown(trigger);
  await wait('Player 1 can use touch alongside Player 2’s gamepad',`${game}.STARSHIP_GAME_STATE.buttons`,buttons=>buttons===0x2000);
  await touchUp();
  await page(`(${game}).testPad.buttons=[{pressed:true}]`);
  await wait('Player 2 button press reaches its slot',`${game}.extraPadReports.at(-1)[2]`,buttons=>buttons===0x8000);
  await page(`(${game}).testPad=null`);
  await wait('Player 2 disconnect releases its slot',`${game}.extraPadReports.at(-1)[1]`,connected=>connected===0);
  assert.deepEqual(await page(`${game}.extraPadReports`),[[1,1,0,0,0],[1,1,0x8000,0,0],[1,0,0,0,0]]);
  await click('change-rom');
  await wait('Offline copy can be managed from the launcher',phase,value=>value==='ready');
  assert.equal(await page('document.getElementById("render-resolution").value'),'balanced');
  await click('save-offline');
  await wait('Remove offline copy works without a connection','document.querySelector("#offline-status").textContent',
    message=>message==='Offline copy removed.');
  assert.equal(await page('document.querySelector("#save-offline").textContent'),'Save for offline');
  assert.deepEqual(report.errors,[],'Browser reported uncaught errors');
  report.status='pass';
  console.log('PASS offline reopen, native controller capture, and cold Reverse playback');
} catch (error) {
  report.failure=String(error);
  console.error(error);
  process.exitCode=1;
} finally {
  await closeBrowser();
  if(server.listening){server.closeAllConnections();await new Promise(done=>server.close(done));}
  await writeFile(join(output,'result.json'),JSON.stringify(report,null,2)+'\n');
}
