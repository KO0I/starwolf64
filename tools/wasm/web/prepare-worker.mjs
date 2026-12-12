import {readRomFile} from './rom-file.mjs';
import {fetchVerified,sha256,archiveNames} from './files.mjs';
// Torch reports this many successful resource parses for the supported US 1.1 ROM.
const expectedAssetCount=13_043;
let busy=false;
self.onmessage=async({data})=>{
  if(busy) return;
  busy=true;
  const logs=[];
  const postProgress=(message,percent)=>self.postMessage({type:'progress',message,percent});
  try {
    const {file,manifest,base}=data;
    postProgress('Checking your ROM');
    const rom=await readRomFile(file,manifest.rom.size);
    if(await sha256(rom)!==manifest.rom.sha256) throw Error('Choose an unmodified Star Fox 64 US v1.1 ROM.');
    postProgress('Loading the asset extractor');
    const [recipe,literals,chatter,wasm,packageData]=await Promise.all(
      ['mod/recipe.json','mod/literals.dat','mod/chatter.dat','extractor/extractor.wasm','extractor/extractor.data']
        .map(path=>fetchVerified(base,path,manifest.files[path])));
    const {default:createExtractor}=await import(new URL('extractor/extractor.mjs',base));
    let stage,percent,processed=0;
    const print=text=>{
      text=String(text);
      logs.push(text);
      if(logs.length>40) logs.shift();
      if(text.startsWith('STARWOLF_STAGE:')) {
        stage=text.slice(15);
        if(stage==='Preparing the game runtime') percent=100;
        postProgress(stage,percent);
      } else if(stage==='Extracting game assets' && text.includes('] > Processed ')) {
        processed++;
        const estimate=Math.min(99,Math.floor(processed*100/expectedAssetCount));
        if(estimate!==percent) {
          percent=estimate;
          postProgress(stage,percent);
        }
      }
    };
    const engine=await createExtractor({wasmBinary:wasm,print,printErr:print,
      locateFile:name=>new URL('extractor/'+name,base).href,
      getPreloadedPackage:()=>packageData.buffer});
    engine.FS.mkdirTree('/mod');
    engine.FS.writeFile('/input.z64',rom);
    for(const [name,bytes] of [['recipe.json',recipe],['literals.dat',literals],['chatter.dat',chatter]])
      engine.FS.writeFile('/mod/'+name,bytes);
    const result=engine.callMain([]);
    if(result!==0) throw Error(logs.findLast(line=>line.startsWith('Preparation failed:'))||'The game could not be prepared.');
    const archives=[];
    for(const name of archiveNames) {
      const bytes=engine.FS.readFile('/output/'+name).slice();
      archives.push({name,bytes,sha256:await sha256(bytes)});
    }
    self.postMessage({type:'complete',archives,rom},[...archives.map(a=>a.bytes.buffer),rom.buffer]);
  } catch(error) {
    self.postMessage({type:'error',message:error.message||String(error),logs});
  }
};
