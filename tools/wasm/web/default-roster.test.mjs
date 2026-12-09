import assert from 'node:assert/strict';
import {test} from 'node:test';
import {applyPilotPreset,defaultSelection,nativeSettings,restoreSiteSelection,validateSelection} from './campaigns.mjs';

const stock=['wolf','krystal','kami','panther'];
const previous=['wolf','panther','krystal','kami'];

test('all campaigns start with the same four pilots in play order',()=>{
  for(const campaign of ['original','custom','reverse']){
    const selection=defaultSelection(campaign);
    assert.deepEqual(selection.pilots,stock);
    const settings=nativeSettings(selection);
    assert.deepEqual(stock.map((_,slot)=>settings['gCrewSlot'+slot]),[0,2,3,1]);
    selection.pilots[0]='bill';
    assert.deepEqual(defaultSelection(campaign).pilots,stock);
  }
});

test('only the unversioned forward default migrates when a site setup is restored',()=>{
  for(const campaign of ['original','custom']){
    const saved={campaign,pilots:previous};
    assert.deepEqual(restoreSiteSelection(saved).pilots,stock);
    assert.deepEqual(restoreSiteSelection({...saved,rosterVersion:2}).pilots,previous);
    assert.deepEqual(validateSelection(saved).pilots,previous); // Prepared editions carry an explicit selection.
  }
  assert.deepEqual(restoreSiteSelection({campaign:'reverse',pilots:previous}).pilots,previous);
  const custom=['bill','katt','vitzy','vitzy'];
  assert.deepEqual(restoreSiteSelection({campaign:'original',pilots:custom}).pilots,custom);
});

test('both cartridge presets use cartridge pilot IDs and match group artwork to its authored crew',()=>{
  const offset=0x101000;
  const bytes=new Uint8Array(offset+32);
  const view=new DataView(bytes.buffer);
  view.setUint32(offset,0x4350494c);
  view.setUint32(offset+4,1);
  bytes.set([11,22,33],offset+20);
  const descriptor={rom_offset:offset,byte_length:12,pilot_ids_offset:8};
  const row={offset:offset+16,size:1,sources:{krystal:[offset+20],panther:[offset+21]},defaultSource:offset+22};
  for(const campaign of ['original','reverse']){
    const apply=(pilots,row)=>applyPilotPreset(bytes,descriptor,{campaign,pilots},[[],[row],[],[]]);
    const labeled={...row,defaultSourcePilots:previous};
    const result=apply(stock,labeled);
    assert.deepEqual([...result.subarray(offset+8,offset+12)],[0,1,2,3]);
    assert.equal(result[offset+16],11);
    assert.equal(apply(previous,labeled)[offset+16],33);
    if(campaign==='original'){
      assert.equal(apply(stock,row)[offset+16],11);
      assert.equal(apply(previous,row)[offset+16],33);
    }
  }
});
