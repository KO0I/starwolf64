#include <SDL_video.h>
#include "libultraship/src/Context.h"
#include "libultraship/src/config/Config.h"

extern "C" SDL_Window* __real_SDL_CreateWindow(const char* title, int x, int y, int w, int h, Uint32 flags);

extern "C" SDL_Window* __wrap_SDL_CreateWindow(const char* title, int x, int y, int w, int h, Uint32 flags) {
    if (Ship::Context::GetInstance()->GetConfig()->GetBool("Window.FixedSize", false)) {
        // Let CSS scale the fixed drawable to the screen. SDL would resize it to the device pixel dimensions.
        flags &= ~(SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI);
    }
    return __real_SDL_CreateWindow(title, x, y, w, h, flags);
}
