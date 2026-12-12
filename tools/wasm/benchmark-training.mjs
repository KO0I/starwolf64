import {once} from 'node:events';

export async function benchmarkTraining(browserUrl, call, training) {
  const socket = new WebSocket(browserUrl);
  let id = 0;
  async function rendererCpu() {
    const reply = once(socket, 'message', {signal: AbortSignal.timeout(5000)});
    socket.send(JSON.stringify({id: ++id, method: 'SystemInfo.getProcessInfo'}));
    const [event] = await reply;
    const {result, error} = JSON.parse(event.data);
    if (error) throw Error(error.message);
    const renderers = result.processInfo.filter(process => process.type === 'renderer');
    if (!renderers.length) throw Error('Chromium reported no renderer processes');
    return new Map(renderers.map(process => [process.id, process.cpuTime]));
  }

  async function checkpoint(frame) {
    const response = await call('Runtime.evaluate', {awaitPromise: true, returnByValue: true,
      expression: `new Promise(resolve => {
        function sample() {
          const state = window.STARSHIP_GAME_STATE;
          if (state.frames < ${frame} || state.frames % 20 !== 0) return;
          window.removeEventListener('starship-game-state', sample);
          resolve({frame: state.frames, time: performance.now(), level: state.level,
            playerState: state.playerState, renderWidth: state.renderWidth, renderHeight: state.renderHeight});
        }
        window.addEventListener('starship-game-state', sample);
      })`});
    const sample = response.result.value;
    if (sample?.level !== 10 || sample.playerState !== 3) throw Error('Training ended during benchmark');
    return sample;
  }

  try {
    await once(socket, 'open', {signal: AbortSignal.timeout(5000)});
    const start = await checkpoint(training.frames + 40);
    const before = await rendererCpu();
    const end = await checkpoint(start.frame + 120);
    const after = await rendererCpu();
    if (end.frame - start.frame !== 120 || before.size !== after.size ||
        [...before.keys()].some(pid => !after.has(pid))) throw Error('Incomplete Training benchmark');
    const cpuMs = [...after].reduce((total, [pid, seconds]) => total + (seconds - before.get(pid)) * 1000, 0);
    const elapsedMs = end.time - start.time;
    return {start, end, frames: 120, elapsedMs, rendererCpuMsPerFrame: cpuMs / 120, fps: 120000 / elapsedMs};
  } finally {
    socket.close();
  }
}
