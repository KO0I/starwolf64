export const pilots = [
  {key:'wolf',name:'Wolf',native:0,rom:0,color:'#ff1e00'},
  {key:'krystal',name:'Krystal',native:2,rom:1,color:'#5a5aff'},
  {key:'kami',name:'Kami',native:3,rom:2,color:'#00dca0'},
  {key:'panther',name:'Panther',native:1,rom:3,color:'#ffdc00'},
  {key:'leon',name:'Leon',native:4,color:'#9ab958'},
  {key:'andrew',name:'Andrew',native:5,color:'#cc93e9'},
  {key:'pigma',name:'Pigma',native:6,color:'#ef9b65'},
  {key:'bill',name:'Bill',native:7,rom:4,color:'#65b579'},
  {key:'katt',name:'Katt',native:8,rom:5,color:'#e68fb9'},
  {key:'vitzy',name:'Vitzy',native:9,rom:6,color:'#e780d0'},
];
export const campaigns = [
  {id:'original',name:'Original campaign',runtime:'native',description:'Original missions and routes, with custom characters and ships.'},
  {id:'custom',name:'Custom forward campaign',runtime:'native',description:'The forward route with the Bolse station and Pigma finale.'},
  {id:'reverse',name:'Reverse campaign',runtime:'native',description:'The Star Fox battle, then Venom 1 backward and the reverse route.'},
];
export function campaignFor(id) {
  const campaign=campaigns.find(c=>c.id===id);
  if(!campaign) throw Error('Unknown campaign choice.');
  return campaign;
}
export function availablePilots(campaign) {
  campaignFor(campaign);
  return pilots;
}
export const crewRoles=['Fox','Peppy','Slippy','Falco'];
const playerRoles=crewRoles.map(role=>role.toLowerCase());
const legacyOriginalRoles=['fox','falco','peppy','slippy'];
const defaultPilots=['wolf','krystal','kami','panther'];
const originalCartridgePilots=['wolf','panther','krystal','kami'];

function samePilots(selected,roster) {
  return selected.length===roster.length&&selected.every((pilot,slot)=>pilot===roster[slot]);
}

export function usesLegacyCartridgeRoster(selection) {
  return samePilots(selection.pilots,defaultPilots);
}

export function defaultSelection(campaign='custom') {
  campaignFor(campaign);
  return {campaign,pilots:[...defaultPilots]};
}
export function validateSelection(selection) {
  const allowed=availablePilots(selection?.campaign);
  if(!Array.isArray(selection.pilots)||selection.pilots.length!==4||selection.pilots.some(key=>!allowed.some(p=>p.key===key)))
    throw Error('Choose a supported character for each pilot.');
  const players=selection.players??1;
  if(!Number.isInteger(players)||players<1||players>4)throw Error('Choose one to four players.');
  return {campaign:selection.campaign,pilots:[...selection.pilots],
    ...(players>1?{players,keyboardLead:!!selection.keyboardLead}:{})};
}
export function nativeSettings(selection) {
  validateSelection(selection);
  return {gOriginalCampaign:Number(selection.campaign==='original'),
    gReverseCampaign:Number(selection.campaign==='reverse'),gCampaignPlayers:selection.players??1,
    gKeyboardLead:Number(!!selection.keyboardLead),
    ...Object.fromEntries(selection.pilots.map((key,slot)=>['gCrewSlot'+slot,pilots.find(p=>p.key===key).native]))};
}
export function restoreSiteSelection(saved) {
  const selection=validateSelection(saved);
  if(saved.rosterVersion===undefined&&selection.campaign!=='reverse'&&samePilots(selection.pilots,originalCartridgePilots)) {
    selection.pilots=[...defaultPilots];
  }
  return selection;
}
export function selectionHues(selection,runtime=campaignFor(selection.campaign).runtime) {
  validateSelection(selection);
  if(runtime!=='emulator') return selection.pilots.map((key,i)=>selection.pilots.slice(0,i).filter(p=>p===key).length*90);
  const ids=selection.pilots.map(key=>pilots.find(p=>p.key===key).rom);
  if(ids.some(id=>!Number.isInteger(id)))throw Error('This lineup is not supported by the cartridge.');
  // Preserve the original four-color assignments for older co-op lineups.
  const paletteSize=ids.some(id=>id>=4)?pilots.filter(p=>Number.isInteger(p.rom)).length:4;
  const used=new Set(ids),seen=new Set();
  return ids.map(id=>{
    if(!seen.has(id)){seen.add(id);return id;}
    for(let n=1;n<paletteSize;n++){const hue=(id+n)%paletteSize;if(!used.has(hue)){used.add(hue);return hue;}}
    throw Error('No distinct pilot color available.');
  });
}
export function applyDownloadPreset(bytes,choice,selection) {
  const roles=choice.rosterSlotOrder??(selection.campaign==='original'?legacyOriginalRoles:playerRoles);
  return applyPilotPreset(bytes,choice.pilotPreset,selection,choice.rosterSlots,roles);
}

export function applyPilotPreset(bytes,descriptor,selection,slotWrites,roles=playerRoles) {
  validateSelection(selection);
  const result=bytes.slice();
  if(slotWrites) {
    if(slotWrites.length!==4||!Array.isArray(roles)||roles.length!==4||!playerRoles.every(role=>roles.includes(role)))
      throw Error('Invalid cartridge roster layout.');
    const assetPilots=roles.map(role=>selection.pilots[playerRoles.indexOf(role)]);
    // Older patches stored the original group artwork without labeling its pilot order.
    const legacyArt=selection.campaign==='reverse'?defaultPilots:originalCartridgePilots;
    for(const [slot,pilot] of assetPilots.entries()) {
      const hue=assetPilots.slice(0,slot).filter(previous=>previous===pilot).length;
      for(const {offset,size,sources,defaultSource,defaultSourcePilots=legacyArt,rowBytes=size,stride=rowBytes} of slotWrites[slot]) {
        const source=defaultSource!==undefined&&samePilots(assetPilots,defaultSourcePilots)
          ?defaultSource:sources[pilot]?.[hue];
        const end=offset+(size/rowBytes-1)*stride+rowBytes;
        if(!Number.isSafeInteger(source)||source<0||!Number.isSafeInteger(size)||size<=0||
           !Number.isSafeInteger(rowBytes)||rowBytes<=0||size%rowBytes!==0||
           !Number.isSafeInteger(stride)||stride<rowBytes||!Number.isSafeInteger(end)||
           !Number.isSafeInteger(offset)||offset<0x101000||source+size>bytes.length||end>bytes.length)
          throw Error('Invalid cartridge asset for '+pilot+'.');
        for(let pos=source,dest=offset;pos<source+size;pos+=rowBytes,dest+=stride) {
          result.set(bytes.subarray(pos,pos+rowBytes),dest);
        }
      }
    }
  }
  if(!descriptor)return result;
  const offset=descriptor.rom_offset;
  const crew=selection.pilots.map(key=>pilots.find(p=>p.key===key));
  const legacyCompatible=crew.every(pilot=>pilot.native<4);
  if(selection.campaign==='reverse'&&crew.some(pilot=>!Number.isInteger(pilot.rom)))throw Error('Unsupported Reverse cartridge pilot.');
  if(!['original','reverse'].includes(selection.campaign)||(!slotWrites&&!legacyCompatible)||
     !Number.isSafeInteger(offset)||offset<0x101000||offset+12>bytes.length||
     descriptor.byte_length!==12||descriptor.pilot_ids_offset!==8) throw Error('Unsupported ROM pilot preset.');
  const view=new DataView(result.buffer,result.byteOffset,result.byteLength);
  if(view.getUint32(offset)!==0x4350494c||view.getUint32(offset+4)!==1) throw Error('The ROM pilot preset does not match this build.');
  const ids=crew.map(pilot=>selection.campaign==='reverse'||pilot.native<4?pilot.rom:pilot.native);
  result.set(ids,offset+8);
  // This block is beyond the cartridge header checksum's 0x1000..0x101000 range.
  return result;
}
