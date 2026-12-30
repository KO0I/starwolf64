import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {validatePlan,introPlan,frameList} from './record_reverse_rom.mjs';

test('bundled sequences validate without launching an emulator',async()=>{
  validatePlan(introPlan);
  validatePlan(JSON.parse(await readFile(new URL('./recordings/flight-controls.json',import.meta.url),'utf8')));
});
test('invalid inputs fail before launching or recording',()=>{
  for(const step of [{hold:{typo:1},durationMs:100},{hold:{fire:2},durationMs:100},
    {hold:{fire:1},durationMs:-1},{waitMs:NaN},{waitFor:{arbitraryAddress:10}},
    {waitFor:{}},{navigate:'ending'},{waitMs:100,screenshot:'ambiguous'},
    {waitMs:100,typo:true},{navigate:'flight',skipIntro:'yes'}]){
    assert.throws(()=>validatePlan({version:1,steps:[step]}));
  }
});
test('video timing follows actual capture gaps, including slow captures',()=>{
  const text=frameList([{ms:0},{ms:100},{ms:450}],700);
  assert.equal(text,"file 'frames/000000.png'\nduration 0.100000\nfile 'frames/000001.png'\nduration 0.350000\nfile 'frames/000002.png'\nduration 0.250000\nfile 'frames/000002.png'\n");
  assert.throws(()=>frameList([],0));
});
