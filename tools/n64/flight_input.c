#include "flight_abi.h"

extern volatile FlightState gFlightState;
extern float gDefaultSfxSource[3], gDefaultMod;
extern int8_t gDefaultReverb;
extern void Original_ArwingBank(void* player);

void Flight_ArwingBank(void* player) {
    if (!Flight_IsActive(player)) {
        Original_ArwingBank(player);
        return;
    }
    if ((gInputPress->button & FLIGHT_C_RIGHT) && !gCallTimer) {
        gFlightState.enabled ^= 1;
        gFlightState.toggles++;
        gInputPress->button &= ~FLIGHT_C_RIGHT;
        Audio_PlaySfx(gFlightState.enabled ? 0x49000019 : 0x4900101A,
                      gDefaultSfxSource, 4, &gDefaultMod, &gDefaultMod, &gDefaultReverb);
    }
    if (!gFlightState.enabled) {
        Original_ArwingBank(player);
        return;
    }

    /* Keep damaged-wing banking while routing the shoulder buttons to yaw. */
    FlightPad* press = gInputPress;
    FlightPad* hold = gInputHold;
    uint16_t pressed = press->button;
    uint16_t held = hold->button;
    press->button &= ~(FLIGHT_Z | FLIGHT_R);
    hold->button &= ~(FLIGHT_Z | FLIGHT_R);
    Original_ArwingBank(player);
    press->button = pressed;
    hold->button = held;
}
