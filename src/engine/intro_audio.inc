#include "intro_cards.h"
#include "intro_audio_data.h"

/* The game thread publishes requests to the audio thread. */
#ifdef _MSC_VER
#include <intrin.h>
static long sIntroAudioRequest;

static void IntroAudio_StoreRequest(int request) {
    _InterlockedExchange(&sIntroAudioRequest, request);
}

static int IntroAudio_LoadRequest(void) {
    return (int) _InterlockedCompareExchange(&sIntroAudioRequest, 0, 0);
}
#else
static int sIntroAudioRequest;

static void IntroAudio_StoreRequest(int request) {
    __atomic_store_n(&sIntroAudioRequest, request, __ATOMIC_RELEASE);
}

static int IntroAudio_LoadRequest(void) {
    return __atomic_load_n(&sIntroAudioRequest, __ATOMIC_ACQUIRE);
}
#endif

static int sIntroAudioLastFrame = -1;
static int sIntroAudioPlaying;
static unsigned int sIntroAudioPosition;

void IntroAudio_SetFrame(int frame) {
    if (frame == 0) IntroAudio_StoreRequest(0);
    if (frame >= INTRO_CHIP_FRAME && sIntroAudioLastFrame < INTRO_CHIP_FRAME) IntroAudio_StoreRequest(1);
    if (frame >= INTRO_CHIRP_FRAME && sIntroAudioLastFrame < INTRO_CHIRP_FRAME) IntroAudio_StoreRequest(2);
    sIntroAudioLastFrame = frame;
}

void IntroAudio_Mix(short* samples, unsigned int frames, int channels) {
    int request = IntroAudio_LoadRequest();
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
