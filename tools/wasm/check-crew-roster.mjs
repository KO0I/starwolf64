import {writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pilots} from './web/campaigns.mjs';

export async function checkCrewRoster({call,value,sleep,output}) {
  const assert=(condition,message)=>{if(!condition)throw Error(message)};
  const restored=await value(`(()=>{
    const keys=['starship-roster','starship-roster-v2'];
    const backups=keys.map(key=>localStorage.getItem(key)),results=[];
    try {
      keys.forEach(key=>localStorage.removeItem(key));
      results.push(storedCrew());
      localStorage.setItem(keys[0],'[0,1,2,3]');results.push(storedCrew());
      localStorage.setItem(keys[0],'[9,8,7,9]');results.push(storedCrew());
      window.STARSHIP_PERSIST_ROSTER([0,1,2,3]);results.push(storedCrew());
      localStorage.setItem(keys[1],'[0,-1,2,3]');results.push(storedCrew());
    } finally {
      keys.forEach((key,i)=>backups[i]===null?localStorage.removeItem(key):localStorage.setItem(key,backups[i]));
    }
    return results;
  })()`);
  assert(JSON.stringify(restored)==='[[0,2,3,1],[0,2,3,1],[9,8,7,9],[0,1,2,3],[0,2,3,1]]',
    'Raw runtime defaults or saved pilot selections did not round-trip');
  const wait=async predicate=>{
    const deadline=Date.now()+12000;
    let state;
    while(Date.now()<deadline) {
      state=await value('window.STARSHIP_ROSTER');
      if(state&&predicate(state))return state;
      await sleep(80);
    }
    throw Error('Roster state timed out: '+JSON.stringify(state));
  };
  const pulse=async button=>{
    await value(`Module._Wasm_SetControllerState(${button},0,0)`);
    await sleep(180);
    await value('Module._Wasm_SetControllerState(0,0,0)');
    await sleep(120);
  };
  const picture=async name=>{
    const shot=await call('Page.captureScreenshot',{format:'png'});
    await writeFile(resolve(output,name+'.png'),Buffer.from(shot.data,'base64'));
  };
  let game=await value('window.STARSHIP_GAME_STATE');
  const inputDeadline=Date.now()+15000;
  while(game.gameFrame<40&&Date.now()<inputDeadline) {
    await sleep(100);
    game=await value('window.STARSHIP_GAME_STATE');
  }
  assert(game.gameFrame>=40,'Title controller lock did not expire');
  if(game.titleCutscene!==0) {
    await pulse(0x1000);
    const deadline=Date.now()+15000;
    while(Date.now()<deadline) {
      game=await value('window.STARSHIP_GAME_STATE');
      if(game.titleCutscene===0)break;
      await sleep(100);
    }
    assert(game.titleCutscene===0,'Start did not skip the intro to the crew selection');
  }
  await sleep(1400);
  let state=await wait(s=>s.ready&&s.selected===-1);
  const original=state.pilots.join(',');
  await pulse(0x0800);
  await sleep(800);
  assert((await value('window.STARSHIP_ROSTER')).pilots.join(',')===original,'Up before selection changed a pilot');
  await picture('roster-initial');
  const visited=[];
  for(let position=0;position<4;position++) {
    await pulse(0x0100);
    state=await wait(s=>s.selected===[2,3,0,1][position]);
    const slot=state.selected;
    visited.push(slot);
    for(let change=0;change<pilots.length;change++) {
      const expected=(state.pilots[slot]+1)%pilots.length;
      await pulse(0x0800);
      state=await wait(s=>s.pilots[slot]===expected);
      if(position===0&&expected>=4)await picture('roster-'+pilots[expected].key);
    }
  }
  assert(state.pilots.join(',')===original,'A full pilot cycle did not restore the original roster');
  for(let position=0;position<4;position++) {
    await pulse(0x0100);
    state=await wait(s=>s.selected===[2,3,0,1][position]);
    const slot=state.selected;
    while(state.pilots[slot]!==4) {
      const expected=(state.pilots[slot]+1)%pilots.length;
      await pulse(0x0800);
      state=await wait(s=>s.pilots[slot]===expected);
    }
  }
  state=await wait(s=>s.pilots.every(p=>p===4));
  assert(state.hues.join(',')==='0,1,2,3','Duplicate pilots do not have four unique hues');
  await picture('roster-four-leons');
  await pulse(0x4000);
  state=await wait(s=>s.selected===-1);
  assert(state.pilots.every(p=>p===4),'B discarded the selected roster');
  await pulse(0x0200);
  await wait(s=>s.selected===1);
  await pulse(0x4000);
  await wait(s=>s.selected===-1);
  assert(await value("localStorage.getItem('starship-roster-v2')")==='[4,4,4,4]','Roster was not saved to browser storage');
  await call('Page.reload');
  const reloadDeadline=Date.now()+45000;
  let ready=false;
  while(Date.now()<reloadDeadline) {
    ready=await value("typeof runtimeReady!=='undefined'&&runtimeReady&&!document.getElementById('launch').disabled");
    if(ready)break;
    await sleep(100);
  }
  assert(ready,'Roster reload runtime did not initialize');
  await call('Runtime.evaluate',{expression:"document.getElementById('launch').click()",userGesture:true});
  state=await wait(s=>s.ready&&s.pilots.every(p=>p===4));
  assert(state.hues.join(',')==='0,1,2,3','Reload lost duplicate hue assignments');
  console.log('PASS: all ten pilots in all four slots, selector arrow, cycling, duplicates and B');
  return {visited,allPilotsEverySlot:true,duplicates:state,persistenceVerified:true};
}
