#!/usr/bin/env python3
"""Verify the real mixer plays the complete source once, across card/frame changes."""
import ctypes
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np

from voice_blips_codec import decode, encode

ROOT = Path(__file__).resolve().parents[1]
RATE = 32000


def main():
    with wave.open(str(ROOT / 'assets/intro/source-audio.wav')) as source:
        original = np.frombuffer(source.readframes(source.getnframes()), dtype='<i2')
    expected = decode(encode(original)).astype('<i2')
    assert len(expected) == len(original), 'The cue must retain every supplied source sample'
    with wave.open(str(ROOT / 'assets/intro/cue.wav')) as preview:
        assert preview.readframes(preview.getnframes()) == expected.tobytes()
    with tempfile.TemporaryDirectory(prefix='intro-audio-') as temporary:
        directory = Path(temporary)
        source = directory / 'mixer.c'
        source.write_text('#include "src/engine/intro_audio.inc"\n'
                          'int chip_frame(void) { return INTRO_CHIP_FRAME; }\n'
                          'int chirp_frame(void) { return INTRO_CHIRP_FRAME; }\n'
                          'int total_frames(void) { return INTRO_TOTAL_FRAMES; }\n')
        library = directory / 'mixer.so'
        subprocess.run(['cc', '-shared', '-fPIC', '-I'+str(ROOT), '-I'+str(ROOT/'include'),
                        str(source), '-o', str(library)], check=True)
        mixer = ctypes.CDLL(str(library))
        mixer.IntroAudio_SetFrame.argtypes = [ctypes.c_int]
        mixer.IntroAudio_Mix.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_uint, ctypes.c_int]
        start, chirp, end = mixer.chip_frame(), mixer.chirp_frame(), mixer.total_frames()
        assert start < chirp < end
        assert start * RATE // 30 + len(expected) <= end * RATE // 30, 'Credit must contain the entire cue'
        for channels in (1, 2, 6):
            for boot in range(2):
                output = []
                for frame in range(end + 30):
                    mixer.IntroAudio_SetFrame(frame)
                    count = (frame+1) * RATE // 30 - frame * RATE // 30
                    # Audio buffers can split a display frame at arbitrary positions.
                    for size in (count // 3, count - count // 3):
                        buffer = (ctypes.c_int16 * (size * channels))()
                        mixer.IntroAudio_Mix(buffer, size, channels)
                        output.append(np.frombuffer(buffer, dtype='<i2').reshape(-1, channels).copy())
                actual = np.concatenate(output)
                reference = np.zeros(len(actual), dtype='<i2')
                first = start * RATE // 30
                reference[first:first+len(expected)] = expected
                assert np.array_equal(actual, np.repeat(reference[:, None], channels, axis=1)), (
                    channels, boot, 'Cue was interrupted, retimed, truncated, or replayed')
        # Mixing remains additive and saturates instead of wrapping the existing soundtrack.
        mixer.IntroAudio_SetFrame(0)
        silence = (ctypes.c_int16 * 2)()
        mixer.IntroAudio_Mix(silence, 1, 2)
        mixer.IntroAudio_SetFrame(start)
        buffer = np.full((len(expected), 2), 32700, dtype='<i2')
        mixer.IntroAudio_Mix(buffer.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), len(expected), 2)
        mixed = np.clip(expected.astype(np.int32)+32700, -32768, 32767).astype('<i2')
        assert np.array_equal(buffer, np.repeat(mixed[:, None], 2, axis=1))
    print(f'PASS: all {len(expected)} source samples ({len(expected)/RATE:.6f}s) flow once without '
          'interruption across CHIP/CHIRP, in mono/stereo/6-channel output and repeated boots')


if __name__ == '__main__':
    main()
