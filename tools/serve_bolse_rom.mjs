import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../',import.meta.url));
export async function startBolseServer({rom=resolve(root,'build/bolse/starwolf64-bolse-experimental.z64'),port=0,campaign='bolse'}={}) {
  await readFile(rom);
  const title=campaign==='reverse'?'Starwolf reverse campaign':'Bolse N64 experiment';
  const missionHelp=campaign==='reverse'?'Begin at Venom and follow the reversed campaign to Corneria. START opens route choices between missions.':'Enter the habitat, defeat both robots, then hold brake over your numbered docking port.';
  const html=`<!doctype html><html lang="en"><meta charset="utf-8"><title>${title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#080d13;color:#c9d9e3;font:15px system-ui}main{max-width:1100px;margin:auto}h1{font-size:20px;margin:16px}p{margin:12px 16px;line-height:1.6}#game{height:calc(100vh - 140px);min-height:400px;background:#000}kbd{color:#8fe4b3}a{color:#8fe4b3}</style>
<main><h1>${title}</h1><div id="game"></div>
<p><kbd>WASD / arrows</kbd> steer · <kbd>X</kbd> fire · <kbd>C</kbd> bomb · <kbd>Shift</kbd> boost · <kbd>Ctrl</kbd> brake · <kbd>Q / E</kbd> bank · <kbd>F</kbd> toggle 6DOF · <kbd>Space</kbd> pause.<br>
${missionHelp} Gamepad: left stick steers, X fires, Y bombs, A boosts, B brakes.</p></main>
<script>
window.EJS_player='#game';window.EJS_core='parallel_n64';window.EJS_gameUrl='/game.z64';
window.EJS_gameName=${JSON.stringify(title)};window.EJS_pathtodata='https://cdn.emulatorjs.org/4.2.3/data/';
window.EJS_startOnLoaded=true;window.EJS_threads=true;window.EJS_disableLocalStorage=true;
window.EJS_defaultOptions={'parallel-n64-disable_expmem':'enabled','virtual-gamepad':'disabled'};
window.EJS_defaultControls={0:{},1:{},2:{},3:{}};window.EJS_volume=.7;
const keys={KeyW:19,ArrowUp:19,KeyS:18,ArrowDown:18,KeyA:17,ArrowLeft:17,KeyD:16,ArrowRight:16,KeyX:0,KeyC:1,ShiftLeft:21,ShiftRight:21,ControlLeft:22,ControlRight:22,KeyQ:12,KeyE:11,KeyF:20,Space:3,Enter:3};
const held=new Set(),applied=new Map();
addEventListener('keydown',e=>{if(keys[e.code]===undefined)return;e.preventDefault();held.add(e.code)});
addEventListener('keyup',e=>{if(keys[e.code]===undefined)return;e.preventDefault();held.delete(e.code)});
addEventListener('blur',()=>held.clear());
function controls(){
 const gm=window.EJS_emulator?.gameManager;
 if(gm&&EJS_emulator.started){
  const values=new Map(Object.values(keys).map(n=>[n,0]));
  for(const key of held){const n=keys[key];values.set(n,n>=16?32767:1)}
  for(const p of navigator.getGamepads?.()||[]){if(!p)continue;
   for(const [i,n] of [[0,21],[1,22],[2,0],[3,1],[4,12],[5,11],[6,1],[7,0],[9,3]])if(p.buttons[i]?.pressed)values.set(n,n>=16?32767:1);
   for(const [axis,pos,neg] of [[0,16,17],[1,18,19]]){const v=p.axes[axis]||0;if(Math.abs(v)>.18)values.set(v>0?pos:neg,Math.round(Math.abs(v)*32767))}
  }
  for(const [n,v] of values)if(applied.get(n)!==v){gm.simulateInput(0,n,v);applied.set(n,v)}
 }
 requestAnimationFrame(controls);
}requestAnimationFrame(controls);
</script><script type="module">import {findRadioRam} from '/ram.mjs';window.findRadioRam=findRadioRam;</script>
<script src="https://cdn.emulatorjs.org/4.2.3/data/loader.js"></script></html>`;
  const server=createServer(async(req,res)=>{
    res.setHeader('Cross-Origin-Opener-Policy','same-origin');
    res.setHeader('Cross-Origin-Embedder-Policy','require-corp');
    res.setHeader('Cache-Control','no-store');
    try {
      const path=new URL(req.url,'http://localhost').pathname;
      if(path==='/'){res.setHeader('Content-Type','text/html');res.end(html);}
      else if(path==='/game.z64'){res.setHeader('Content-Type','application/octet-stream');res.end(await readFile(rom));}
      else if(path==='/ram.mjs'){res.setHeader('Content-Type','text/javascript');res.end(await readFile(resolve(root,'browser/crew-chatter.mjs')));}
      else{res.writeHead(404);res.end();}
    }catch(error){res.writeHead(500);res.end(String(error));}
  });
  await new Promise((yes,no)=>{server.once('error',no);server.listen(port,'127.0.0.1',yes)});
  return {server,url:'http://127.0.0.1:'+server.address().port};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const args=process.argv.slice(2),option=(key,fallback)=>args.includes(key)?args[args.indexOf(key)+1]:fallback;
  const running=await startBolseServer({rom:resolve(option('--rom',resolve(root,'build/bolse/starwolf64-bolse-experimental.z64'))),port:Number(option('--port','8668')),campaign:option('--campaign','bolse')});
  console.log('Bolse N64 emulator: '+running.url);
}
