import test from 'node:test';
import assert from 'node:assert/strict';
import {fetchVerified,sha256} from './files.mjs';

function environment(t){
  const rows=new Map(),url=v=>typeof v==='string'?v:v.url||v.href;
  const cache={async match(k){return rows.get(url(k))?.clone();},async put(k,v){rows.set(url(k),v.clone());},
    async delete(k){return rows.delete(url(k));},async keys(){return [...rows.keys()].map(url=>({url}));}};
  const original={fetch:globalThis.fetch,caches:globalThis.caches};
  t.after(()=>{globalThis.fetch=original.fetch;if(original.caches===undefined)delete globalThis.caches;else globalThis.caches=original.caches;});
  globalThis.caches={async open(){return cache;}};
  let data=new Uint8Array([1,2,3]),requests=0;
  globalThis.fetch=async()=>{requests++;return new Response(data);};
  return {cache,rows,get requests(){return requests;},set data(value){data=value;},
    async load(){return fetchVerified('https://lounge.example/','extractor/tool.wasm',{size:data.length,sha256:await sha256(data)});}};
}
test('verified resources survive reloads and a changed hash replaces only that resource',async t=>{
  const e=environment(t);await e.load();await e.load();assert.equal(e.requests,1);
  e.rows.set('https://lounge.example/unrelated',new Response('keep'));
  e.data=new Uint8Array([4,5]);assert.deepEqual(await e.load(),new Uint8Array([4,5]));
  assert.equal(e.requests,2);assert.equal(e.rows.size,2);
  assert.ok([...e.rows.keys()].some(k=>k.includes('starwolf-sha256=')));
});
test('corrupt cached bytes are repaired before being returned',async t=>{
  const e=environment(t);await e.load();e.rows.set([...e.rows.keys()][0],new Response('corrupt'));
  assert.deepEqual(await e.load(),new Uint8Array([1,2,3]));assert.equal(e.requests,2);
});
test('missing, rejected or full browser storage does not prevent verified downloads',async t=>{
  const e=environment(t);delete globalThis.caches;await e.load();
  globalThis.caches={async open(){throw Error('disabled');}};await e.load();
  globalThis.caches={async open(){return {...e.cache,async put(){throw Error('quota');}};}};await e.load();
  assert.equal(e.requests,3);
});
test('incorrect network bytes are neither accepted nor cached',async t=>{
  const e=environment(t);
  await assert.rejects(fetchVerified('https://lounge.example/','tool.wasm',{size:3,sha256:'0'.repeat(64)}),/verification/);
  assert.equal(e.rows.size,0);
  await assert.rejects(fetchVerified('https://lounge.example/','../secret',{size:3,sha256:'0'.repeat(64)}),/description/);
  assert.equal(e.requests,1);
});
