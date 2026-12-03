import {fetchVerified,validateArchives} from './files.mjs';
import {zipStored} from './zip.mjs';
import {prepareClip,mix} from './sfx-audio.mjs';

export async function renderSoundEffects({archives,manifest,base,progress,signal}) {
  validateArchives(archives);
  const catalogBytes=await fetchVerified(base,'sound-effects.json',manifest.files['sound-effects.json']);
  const records=JSON.parse(new TextDecoder().decode(catalogBytes));
  const renderer=document.createElement('iframe');
  renderer.hidden=true;renderer.title='Preparing local sound effects';
  renderer.src=new URL('runtime/sfx-renderer.html',base).href;
  document.body.append(renderer);
  const urls=[];
  const url=blob=>{const value=URL.createObjectURL(blob);urls.push(value);return value;};
  try {
    const deadline=Date.now()+90000;
    while(!renderer.contentWindow?.STARSHIP_SFX_READY) {
      signal?.throwIfAborted();
      if(Date.now()>deadline)throw Error('The sound renderer did not initialize. Try again.');
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    const clips=await new Promise((resolve,reject)=>{
      const clips=[],timer=setTimeout(()=>reject(Error('Sound preparation timed out. Try again.')),180000);
      const abort=()=>{clearTimeout(timer);reject(signal.reason);};
      signal?.addEventListener('abort',abort,{once:true});
      const finish=(error)=>{
        clearTimeout(timer);signal?.removeEventListener('abort',abort);
        error?reject(error):resolve(clips);
      };
      renderer.contentWindow.STARSHIP_INSTALL_SFX_ASSETS(archives,records,{
        clip(index,pcm) {
          try {
            if(index!==clips.length||index>=records.length)throw Error('Sound preparation returned an unexpected clip');
            clips.push(prepareClip(pcm));
            progress('Preparing sound effects: '+clips.length+' of '+records.length);
          } catch(error) {finish(error);}
        },
        complete(){finish(clips.length===records.length?null:Error('Sound preparation was incomplete'));},
        error(message){finish(Error(message));}
      });
    });
    signal?.throwIfAborted();
    const tracks=records.map((record,index)=>({...record,seconds:clips[index].seconds,
      filename:record.file.split('/').at(-1),file:url(new Blob([clips[index].bytes],{type:'audio/wav'}))}));
    const files=records.map((record,index)=>({name:record.file,bytes:clips[index].bytes}));
    files.push({name:'Starship sound effects.m3u8',bytes:new TextEncoder().encode('#EXTM3U\n'+records.map((record,index)=>
      '#EXTINF:'+clips[index].seconds+','+record.title+'\n'+record.file+'\n').join(''))});
    const downloads={
      bundle:url(zipStored(files)),
      mix:url(new Blob([mix(clips)],{type:'audio/wav'}))
    };
    return {tracks,downloads,dispose(){urls.forEach(value=>URL.revokeObjectURL(value));}};
  } catch(error) {urls.forEach(value=>URL.revokeObjectURL(value));throw error;}
  finally {renderer.remove();}
}
