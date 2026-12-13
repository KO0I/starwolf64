// Match recorded browser output to the selected pilot at the bank's authored playback rate.
export function checkPilotWaveform(bank, pilot, samples, outputRate) {
  const profile = [0, 1, 3, 2, 6, 7, 8, 9, 10, 4][pilot];
  const sourceRate = bank.readUInt32LE(4);
  const profileSize = 4 + 16 * 8;
  const pcmStart = 16 + bank.readUInt32LE(8) * profileSize;
  const table = 16 + profile * profileSize + 4;
  const rate = 8000;
  const output = Float32Array.from({length: Math.floor(samples.length * rate / outputRate)},
    (_, i) => samples[Math.floor(i * outputRate / rate)]);
  const energy = new Float64Array(output.length + 1);
  for (let i = 0; i < output.length; ++i) energy[i + 1] = energy[i] + output[i] ** 2;

  const correlations = [];
  for (let grain = 0; grain < 6; ++grain) {
    const start = bank.readUInt32LE(table + grain * 8);
    const frames = bank.readUInt32LE(table + grain * 8 + 4);
    const reference = Float32Array.from({length: Math.floor(frames * rate / sourceRate)},
      (_, i) => bank.readInt16LE(pcmStart + (start + Math.floor(i * sourceRate / rate)) * 2) / 32768);
    const power = reference.reduce((sum, x) => sum + x * x, 0);
    let best = 0;
    for (let i = 0; i + reference.length <= output.length; ++i) {
      const norm = Math.sqrt(power * (energy[i + reference.length] - energy[i]));
      if (norm < 0.001) continue;
      let dot = 0;
      for (let j = 0; j < reference.length; ++j) dot += reference[j] * output[i + j];
      best = Math.max(best, dot / norm);
    }
    correlations.push(best);
  }
  if (correlations.filter(value => value >= 0.8).length < 2)
    throw Error('Browser PCM does not match pilot ' + pilot + ' at source pitch: ' + correlations.join(', '));
  return correlations;
}
