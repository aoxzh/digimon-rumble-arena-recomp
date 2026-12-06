/*
 * android_main_shim.c — runs when the game library is loaded, before SDL_main.
 * Parks the process in the app's files/runtime directory where the Android
 * launcher stages game.toml, OpenBIOS, saves/ and the player's own disc image,
 * and disables the forensic VRAM display-ring readback by default on Android.
 */
#include <unistd.h>
#include <stdlib.h>

#ifndef DRA_ANDROID_FILES_DIR
#define DRA_ANDROID_FILES_DIR "/data/user/0/com.aoxzh.digimonrumblearena/files/runtime"
#endif

__attribute__((constructor)) static void dra_android_init(void)
{
    /* Avoid per-frame full-VRAM readback (~15 ms/frame on Mali/Adreno). */
    setenv("PSX_DISPLAY_RING", "0", 0);

    const char *env_dir = getenv("DRA_RUNTIME_DIR");
    if (env_dir && *env_dir && chdir(env_dir) == 0)
        return;
    if (chdir(DRA_ANDROID_FILES_DIR) == 0)
        return;
    (void)chdir("/data/user/0/com.aoxzh.digimonrumblearena/files");
}
