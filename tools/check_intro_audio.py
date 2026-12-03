import ctypes,subprocess,wave
from pathlib import Path
root=Path(__file__).resolve().parents[1]
Path('/tmp/intro-audio-test.c').write_text('#include "src/engine/intro_audio.inc"\n')
subprocess.run(['cc','-shared','-fPIC','-I'+str(root),'-I'+str(root/'include'),'/tmp/intro-audio-test.c','-o','/tmp/intro-audio-test.so'],check=True)
x=ctypes.CDLL('/tmp/intro-audio-test.so')
for frame,word in [(0,None),(180,None),(210,'chip'),(240,'chirp')]:
 x.IntroAudio_SetFrame(frame)
 buf=(ctypes.c_int16*(32000*2))();x.IntroAudio_Mix(buf,32000,2)
 if word:
  with wave.open(str(root/'assets/intro'/f'{word}.wav')) as f:data=f.readframes(f.getnframes())
  raw=bytes(buf);left=b''.join(raw[i:i+2] for i in range(0,len(raw),4));right=b''.join(raw[i+2:i+4] for i in range(0,len(raw),4))
  assert left==right==data+bytes(64000-len(data))
  empty=(ctypes.c_int16*2048)();x.IntroAudio_Mix(empty,1024,2);assert not any(empty)
 else:assert not any(buf)
 print('PASS',frame,word or 'silent')
