import {spawn} from 'node:child_process';
import {openSync,closeSync} from 'node:fs';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {missionLevels} from './check-mission-flow.mjs';

const root=fileURLToPath(new URL('../../',import.meta.url));
const option=name=>{const index=process.argv.indexOf(name);return index<0?undefined:process.argv[index+1];};
const inputs=option('--runtime-inputs');
if(!inputs) throw Error('--runtime-inputs is required');
const build=resolve(option('--build-dir')||resolve(root,'build/wasm/mission-flow'));
const output=resolve(option('--output')||resolve(root,'build/mission-flow/browser-entry'));
const requested=process.argv.flatMap((argument,index)=>argument==='--level'?[process.argv[index+1]]:[]);
const levels=requested.length?requested:Object.keys(missionLevels);
if(levels.some(level=>!(level in missionLevels))) throw Error('Unknown mission');
const manifest={};
for(const name of ['sf64.o2r','starship.o2r','mods/wolfen.o2r'])
  manifest[name]=createHash('sha256').update(await readFile(resolve(inputs,name))).digest('hex');
manifest['Starship.wasm']=createHash('sha256').update(await readFile(resolve(build,'Starship.wasm'))).digest('hex');
await mkdir(output,{recursive:true});
const report={status:'incomplete',requestedLevels:levels,inputSha256:manifest,results:[]};
for(const level of levels) {
  const directory=resolve(output,level);
  await mkdir(directory);
  console.log('Checking browser entry '+level);
  const log=openSync(resolve(directory,'runner.log'),'w');
  const child=spawn(process.execPath,[resolve(root,'tools/wasm/check-webgl.mjs'),'--game','--build-dir',build,
    '--base',resolve(inputs,'sf64.o2r'),'--port',resolve(inputs,'starship.o2r'),
    '--mod',resolve(inputs,'mods/wolfen.o2r'),'--mission-flow','entry','--mission-level',level,
    '--output',directory],{cwd:root,stdio:['ignore',log,log]});
  let exitCode;
  try {
    exitCode=await new Promise((done,reject)=>{child.once('error',reject);child.once('exit',done);});
  } finally {closeSync(log);}
  const actual=JSON.parse(await readFile(resolve(directory,'result.json'),'utf8'));
  const passed=exitCode===0&&!actual.failure&&actual.result?.missionFlow?.status==='pass';
  report.results.push({mission:level,status:passed?'pass':'fail',
    entry:actual.result?.missionFlow?.observations?.stable||actual.result?.missionFlow?.entry,
    failure:actual.failure,artifact:resolve(directory,'result.json')});
  report.status=report.results.some(result=>result.status!=='pass')?'fail':
    report.results.length===levels.length?'pass':'incomplete';
  await writeFile(resolve(output,'result.json'),JSON.stringify(report,null,2)+'\n');
  console.log((passed?'PASS: ':'FAIL: ')+level);
}
process.exitCode=report.status==='pass'?0:1;
