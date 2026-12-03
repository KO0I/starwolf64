#pragma once
#if defined(__EMSCRIPTEN__) && defined(STARSHIP_GAMEPLAY_PROBES) && STARSHIP_GAMEPLAY_PROBES
#ifdef __cplusplus
extern "C" {
#endif
int Wasm_RequestMissionProbe(int sequence, int command, int level);
void MissionFlowProbe_Update(void);
#ifdef __cplusplus
}
#endif
#endif
