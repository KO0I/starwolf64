import assert from 'node:assert/strict';
import {test} from 'node:test';
import {applyDownloadPreset,applyPilotPreset,crewRoles,defaultSelection,nativeSettings,restoreSiteSelection,usesLegacyCartridgeRoster,validateSelection} from './campaigns.mjs';

const stock=['wolf','krystal','kami','panther'];
const previous=['wolf','panther','krystal','kami'];

test('all campaigns start with the same four pilots in play order',()=>{
  for(const campaign of ['original','custom','reverse']){
    const selection=defaultSelection(campaign);
    assert.deepEqual(Object.fromEntries(crewRoles.map((role,i)=>[role,selection.pilots[i]])),
      {Fox:'wolf',Peppy:'krystal',Slippy:'kami',Falco:'panther'});
    assert(usesLegacyCartridgeRoster(selection));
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
    assert(!usesLegacyCartridgeRoster(saved));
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

test('selecting a lineup writes it to the correct story roles in each cartridge layout',()=>{
  const offset=0x101000,bytes=new Uint8Array(offset+24);
  const names=['bill','katt','vitzy','wolf'];
  const sources=Object.fromEntries(names.map((name,i)=>[name,[offset+i]]));
  bytes.set([11,22,33,44],offset);
  const rosterSlots=names.map((_,i)=>[{offset:offset+8+i,size:1,sources}]);
  const roles=['fox','peppy','slippy','falco'];
  const rows=(choice,campaign)=>[...applyDownloadPreset(bytes,choice,{campaign,pilots:names}).slice(offset+8,offset+12)];
  assert.deepEqual(rows({rosterSlots,rosterSlotOrder:roles},'original'),[11,22,33,44]);
  assert.deepEqual(rows({rosterSlots},'original'),[11,44,22,33]);
  assert.deepEqual(rows({rosterSlots},'reverse'),[11,22,33,44]);
});
