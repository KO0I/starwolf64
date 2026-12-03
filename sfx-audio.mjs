export function wav(pcm) {
  const bytes=new Uint8Array(44+pcm.length*2),view=new DataView(bytes.buffer);
  const text=(offset,value)=>{for(let i=0;i<value.length;i++)bytes[offset+i]=value.charCodeAt(i);};
  text(0,'RIFF');view.setUint32(4,bytes.length-8,true);text(8,'WAVEfmt ');
  view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,2,true);
  view.setUint32(24,32000,true);view.setUint32(28,128000,true);view.setUint16(32,4,true);view.setUint16(34,16,true);
  text(36,'data');view.setUint32(40,pcm.length*2,true);
  for(let i=0;i<pcm.length;i++)view.setInt16(44+i*2,pcm[i],true);
  return bytes;
}
export function prepareClip(samples) {
  const pcm=new Int16Array(samples);
  if(!pcm.length||pcm.length%2) throw Error('Incomplete stereo sound');
  let first=-1,last=-1,peak=0;
  for(let i=0;i<pcm.length;i+=2) {
    const level=Math.max(Math.abs(pcm[i]),Math.abs(pcm[i+1]));
    peak=Math.max(peak,level);
    if(level>8){if(first<0)first=i/2;last=i/2;}
  }
  if(first<0) throw Error('A sound rendered without audio');
  if(peak>=32767) throw Error('A sound exceeded the recording level');
  const trimmed=pcm.slice(Math.max(0,first-1600)*2,Math.min(pcm.length/2,last+9601)*2);
  return {pcm:trimmed,bytes:wav(trimmed),seconds:trimmed.length/64000,peak};
}
export function mix(clips) {
  const size=clips.reduce((sum,clip)=>sum+clip.pcm.length+32000,0);
  const pcm=new Int16Array(size);
  let offset=0;
  for(const clip of clips){pcm.set(clip.pcm,offset);offset+=clip.pcm.length+32000;}
  return wav(pcm);
}
