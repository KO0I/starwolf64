import test from 'node:test';
import assert from 'node:assert/strict';
import {campaigns,defaultSelection,validateSelection,nativeSettings,availablePilots,applyPilotPreset} from './campaigns.mjs';

test('each campaign has a distinct Starship configuration and accepts all pilots',()=>{
  for(const {id,runtime} of campaigns) {
    assert.equal(runtime,'native');
    assert.equal(availablePilots(id).length,10);
    for(let players=1;players<=4;players++){
      const selection=validateSelection({...defaultSelection(id),players,keyboardLead:true});
      const settings=nativeSettings(selection);
      assert.equal(settings.gOriginalCampaign,Number(id==='original'));
      assert.equal(settings.gReverseCampaign,Number(id==='reverse'));
      assert.equal(settings.gCampaignPlayers,players);
      assert.equal(settings.gKeyboardLead,Number(players>1));
    }
  }
  assert.throws(()=>validateSelection({...defaultSelection(),players:5}));
});

test('reverse ROM keeps its cartridge pilot IDs and leaves the input untouched',()=>{
  const offset=0x101000,bytes=new Uint8Array(offset+12),view=new DataView(bytes.buffer);
  view.setUint32(offset,0x4350494c);view.setUint32(offset+4,1);
  const descriptor={rom_offset:offset,byte_length:12,pilot_ids_offset:8};
  const selection={campaign:'reverse',pilots:['panther','krystal','kami','wolf']};
  const patched=applyPilotPreset(bytes,descriptor,selection);
  assert.deepEqual([...patched.slice(-4)],[3,1,2,0]);
  assert.deepEqual([...bytes.slice(-4)],[0,0,0,0]);
  selection.pilots[0]='leon';
  assert.equal(nativeSettings(selection).gCrewSlot0,4);
  assert.throws(()=>applyPilotPreset(bytes,descriptor,selection));
});
