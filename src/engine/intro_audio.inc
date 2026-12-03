#include "intro_cards.h"
#include "intro_audio_data.h"

static int sIntroAudioRequest;
static int sIntroAudioLastFrame = -1;
static int sIntroAudioPlaying;
static unsigned int sIntroAudioPosition;

void IntroAudio_SetFrame(int frame) {
    if (frame == 0) __atomic_store_n(&sIntroAudioRequest, 0, __ATOMIC_RELEASE);
    if (frame >= INTRO_CHIP_FRAME && sIntroAudioLastFrame < INTRO_CHIP_FRAME) __atomic_store_n(&sIntroAudioRequest, 1, __ATOMIC_RELEASE);
    if (frame >= INTRO_CHIRP_FRAME && sIntroAudioLastFrame < INTRO_CHIRP_FRAME) __atomic_store_n(&sIntroAudioRequest, 2, __ATOMIC_RELEASE);
    sIntroAudioLastFrame = frame;
}

void IntroAudio_Mix(short* samples, unsigned int frames, int channels) {
    int request = __atomic_load_n(&sIntroAudioRequest, __ATOMIC_ACQUIRE);
    const unsigned char* adpcm;
    unsigned int count, i;
    int channel;
    if (request != sIntroAudioPlaying) {
        sIntroAudioPlaying = request;
        sIntroAudioPosition = 0;
    }
    if (!request) return;
    adpcm = request == 1 ? sIntroChipAudio : sIntroChirpAudio;
    count = request == 1 ? INTRO_CHIP_SAMPLES : INTRO_CHIRP_SAMPLES;
    for (i = 0; i < frames && sIntroAudioPosition < count; i++, sIntroAudioPosition++) {
        /* The voice encoder uses a zero predictor book: each nibble is a scaled residual. */
        unsigned int block = (sIntroAudioPosition / 16) * 9;
        unsigned int nibble = sIntroAudioPosition % 16;
        int value = adpcm[block + 1 + nibble / 2];
        value = nibble & 1 ? value & 15 : value >> 4;
        if (value >= 8) value -= 16;
        value *= 1 << (adpcm[block] >> 4);
        for (channel = 0; channel < channels; channel++) {
            int mixed = samples[i * channels + channel] + value;
            samples[i * channels + channel] = mixed > 32767 ? 32767 : mixed < -32768 ? -32768 : mixed;
        }
    }
}
