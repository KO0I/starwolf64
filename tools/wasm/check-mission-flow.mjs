import {writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';

export const missionLevels = {
  corneria: 0, meteo: 1, 'sector-x': 2, 'area-6': 3, 'sector-y': 5,
  'venom-1': 6, solar: 7, zoness: 8, andross: 9, macbeth: 11, titania: 12,
  aquas: 13, fortuna: 14, katina: 16, bolse: 17, 'sector-z': 18, 'venom-2': 19,
};

const levels = missionLevels;

export async function checkMissionFlow({call, value, sleep, output, mission, scenario, timeout = 240000}) {
  if (!(mission in levels)) throw Error('Unknown mission '+mission);
  if (!['entry', 'checkpoint-retry', 'granga-complete', 'pigma-finale', 'skip-intro', 'skip-finale-intro'].includes(scenario))
    throw Error('Unknown mission scenario '+scenario);
  if (scenario === 'granga-complete' && mission !== 'corneria') throw Error('Granga scenario requires Corneria');
  const finale = scenario === 'pigma-finale' || scenario === 'skip-finale-intro';
  const skipIntro = scenario === 'skip-intro' || scenario === 'skip-finale-intro';
  const report = {mission, scenario, fixtureAssisted: true, naturalPlaythrough: false, samples: [], events: []};
  const save = () => writeFile(resolve(output, 'mission-flow.json'), JSON.stringify(report, null, 2)+'\n');
  let sequence = 0;
  const sample = async () => {
    const state = await value('window.STARSHIP_MISSION_PROBE');
    if (state && state.frame !== report.samples.at(-1)?.frame) {
      report.samples.push(state);
      if (!report.introScreenshot && state.game===7 && state.player===2 && state.frame>200) {
        const shot=await call('Page.captureScreenshot',{format:'png'});
        await writeFile(resolve(output,'mission-intro.png'),Buffer.from(shot.data,'base64'));
        report.introScreenshot=true;
      }
      await save();
    }
    return state;
  };
  const wait = async (predicate, description, duration = timeout) => {
    const deadline = Date.now()+duration;
    let state;
    while (Date.now() < deadline) {
      state = await sample();
      if (await value('!!window.STARSHIP_GAME_ERROR')) throw Error('Game crashed during '+description);
      if (state && predicate(state)) return state;
      await sleep(100);
    }
    throw Error(description+' timed out: '+JSON.stringify(state));
  };
  const request = async (command, evidence) => {
    const seq = ++sequence;
    const before = await sample();
    const queued = await value('Module._Wasm_RequestMissionProbe('+seq+','+command+','+levels[mission]+')');
    if (queued !== 0) throw Error('Mission command rejected before queue: '+JSON.stringify({seq, command, queued, before}));
    const after = await wait(state => state.seq === seq, 'Command acknowledgement', 15000);
    report.events.push({seq, command, evidence, before, after});
    await save();
    if (after.error !== 0) throw Error('Mission command rejected by engine: '+JSON.stringify(after));
    return after;
  };
  try {
    if (!await value('typeof Module._Wasm_RequestMissionProbe==="function"'))
      throw Error('Verification build has no mission fixture export');
    await wait(state => state.game === 2, 'Title readiness', 30000);
    if (await value('Module._Wasm_RequestMissionProbe(1,999,0)') >= 0)
      throw Error('Unknown fixture command was accepted');
    await request(finale ? 7 : 1, 'Queue the normal mission launch');
    const isPlaying = state => state.game === 7 && state.play === 2 && state.level === levels[mission];
    const isActive = state => isPlaying(state) && state.player === 3 && state.csTimer === 0;
    if (skipIntro) {
      const intro = await wait(state => isPlaying(state) && state.player === 2, 'Mission intro');
      const deadline = intro.frame + 45;
      try {
        await value('Module._Wasm_SetControllerState(0x1000,0,0)');
        report.entry = await wait(state => isActive(state) || state.frame >= deadline, 'Start skips the intro', 15000);
      } finally {
        await value('Module._Wasm_SetControllerState(0,0,0)');
      }
      if (!isActive(report.entry) || report.entry.frame >= deadline)
        throw Error('Start did not skip the mission intro: '+JSON.stringify({intro, entry:report.entry}));
      if (finale && (report.entry.levelPhase !== 1 || report.entry.bossHealth !== 780 || report.entry.capacity !== 3))
        throw Error('Skipping disturbed the Pigma finale: '+JSON.stringify(report.entry));
      report.observations = {intro, entry:report.entry};
    } else {
      report.entry = await wait(isActive, 'Normal mission entry');
    }
    if (skipIntro) {
      await wait(state => isActive(state) && state.frame >= report.entry.frame + 30, 'Flight continues after Start');
    } else if (scenario === 'entry') {
      const expectedForm=['macbeth','titania'].includes(mission)?1:mission==='aquas'?2:0;
      const expectedMode=['fortuna','katina','bolse','sector-z','venom-2'].includes(mission)?1:0;
      if(report.entry.form!==expectedForm||report.entry.mode!==expectedMode)
        throw Error('Mission entered with wrong vehicle or mode: '+JSON.stringify(report.entry));
      const frame=report.entry.frame+(mission==='venom-2'?700:30);
      const stable=await wait(state=>state.frame>=frame&&state.player===3,'Stable mission entry');
      const camera=await value('window.STARSHIP_GAME_STATE');
      if(camera?.gameState!==7||camera.level!==levels[mission]||
          !['playerX','playerY','path','playerPitch','playerYaw','playerRoll','cameraRoll'].every(key=>Number.isFinite(camera[key])))
        throw Error('Invalid mission camera or player state: '+JSON.stringify(camera));
      report.observations = {entry: report.entry,stable,camera};
    } else if (scenario === 'checkpoint-retry') {
      await request(2, 'Prepare stock checkpoint approach; tank uses the real collision helper at stock height');
      const checkpoint = await wait(state => state.savedIndex >= 40 && state.savedPath > 0, 'Checkpoint pickup');
      if (checkpoint.savedHits !== 27 || checkpoint.capacity !== (checkpoint.form === 2 ? 1 : 3))
        throw Error('Checkpoint inventory/score mismatch: '+JSON.stringify(checkpoint));
      await wait(state => state.heal === 0, 'Checkpoint healing', 15000);
      const damage = await sample();
      await request(3, 'Apply real incoming damage to a wounded player; engine owns death and retry');
      const down = await wait(state => [4,6].includes(state.player) || state.lives < damage.lives,
        'Player death', 15000);
      const retried = await wait(state => state.game === 7 && state.play === 2 &&
        state.player === 3 && state.lives === damage.lives-1, 'Checkpoint restart');
      if (retried.savedIndex !== checkpoint.savedIndex || Math.abs(retried.savedPath-checkpoint.savedPath) > 1 ||
          retried.path-checkpoint.savedPath < 0 || retried.path-checkpoint.savedPath > 1800 ||
          retried.hits !== checkpoint.savedHits || retried.capacity !== 1 ||
          retried.preference !== 1 || !!retried.uses6dof !== (checkpoint.form === 0))
        throw Error('Checkpoint restart did not restore expected state: '+JSON.stringify({checkpoint, retried}));
      await wait(state=>state.frame>=retried.frame+180&&state.player===3,'Stable underwater or vehicle view');
      report.observations = {checkpoint, damage, down, retried};
    } else if (scenario === 'pigma-finale') {
      const encounter=report.entry;
      if(encounter.levelPhase!==1||encounter.bossHealth!==780||encounter.capacity!==3||
          encounter.preference!==1||!encounter.uses6dof)
        throw Error('Wrong Pigma finale entry: '+JSON.stringify(encounter));
      const attacking=await wait(s=>s.gorgonAttacking&&s.bossHealth===780,'Real Gorgon attack');
      const attackShot=await call('Page.captureScreenshot',{format:'png'});
      await writeFile(resolve(output,'finale-attack.png'),Buffer.from(attackShot.data,'base64'));
      const damage=await request(3,'Apply real fatal damage during the finale');
      await wait(s=>s.player===4||s.lives<damage.lives,'Real finale player death',15000);
      const retried=await wait(s=>s.game===7&&s.play===2&&s.player===3&&s.lives===damage.lives-1,'Finale retry');
      if(retried.levelPhase!==1||retried.bossHealth!==780||retried.savedIndex!==0||retried.capacity!==1||
          retried.preference!==1||!retried.uses6dof)
        throw Error('Wrong finale retry: '+JSON.stringify(retried));
      await request(8,'Prepare a living exposed Gorgon core after prior armor damage');
      await request(9,'Deliver incoming beam damage; native Gorgon owns death and completion');
      const defeated=await wait(s=>s.player===7&&s.bossHealth===0,'Real Gorgon defeat',15000);
      const victoryFrame=defeated.frame+400;
      await wait(s=>s.frame>=victoryFrame&&s.player===7,'Coastal victory camera');
      const victoryShot=await call('Page.captureScreenshot',{format:'png'});
      await writeFile(resolve(output,'finale-victory.png'),Buffer.from(victoryShot.data,'base64'));
      const ending=await wait(s=>s.finaleCompleted&&s.game!==7,'Coastal ending and credits');
      report.observations={encounter,attacking,damage,retried,defeated,ending};
    } else {
      await request(4, 'Load the real stock Granga encounter; engine owns the all-range transition');
      const encounter = await wait(state => state.mode === 1 && state.player === 3 &&
        state.bossId === 292 && state.backpackHealth > 0, 'Granga encounter');
      await request(5, 'Prepare a live low-health backpack');
      await request(6, 'Deliver incoming beam damage; engine owns boss defeat');
      const defeated = await wait(state => state.player === 7 && state.backpackHealth <= 0, 'Granga defeat', 15000);
      const map = await wait(state => state.game === 4 && state.missionNumber >= 1, 'Full completion and map dispatch');
      if (map.missionStatus !== 0 || map.nextPlanet !== 0 || map.capacity !== 3 || map.preference !== 1)
        throw Error('Corneria completion route/inventory mismatch: '+JSON.stringify(map));
      report.observations = {encounter, defeated, map};
    }
    const shot = await call('Page.captureScreenshot', {format:'png'});
    await writeFile(resolve(output, 'mission-flow.png'), Buffer.from(shot.data, 'base64'));
    report.status = 'pass';
    await save();
    return report;
  } catch (error) {
    report.status = 'fail';
    report.error = String(error.stack || error);
    await save();
    throw error;
  }
}
