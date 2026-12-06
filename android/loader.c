/*
 * loader.c — libdraloader.so: zero-game-data Android JNI bridge.
 *
 * A public release APK carries NO recompiled game library. Once the Android
 * launcher builds (or receives from PC) <files>/game/libDigimonRumbleArena.so
 * from the player's own disc, GameActivity loads libdraloader.so and invokes
 * nativeLoadGame(path) which sets DRA_RUNTIME_DIR and loads the game shared
 * library via dlopen(path, RTLD_NOW | RTLD_GLOBAL).
 */
#include <android/log.h>
#include <dlfcn.h>
#include <jni.h>
#include <stdlib.h>
#include <unistd.h>

#define TAG "DraLoader"

static void *g_game_handle = NULL;

JNIEXPORT jstring JNICALL
Java_com_aoxzh_digimonrumblearena_GameActivity_nativePrepareAndLoad(
    JNIEnv *env, jclass clazz, jstring jRuntimeDir, jstring jLibPath)
{
    (void)clazz;
    const char *rt = (*env)->GetStringUTFChars(env, jRuntimeDir, NULL);
    const char *lp = (*env)->GetStringUTFChars(env, jLibPath, NULL);
    jstring result = NULL;

    if (rt && *rt) {
        setenv("DRA_RUNTIME_DIR", rt, 1);
        setenv("PSX_DISPLAY_RING", "0", 0);
        (void)chdir(rt);
    }

    if (!g_game_handle) {
        if (lp && *lp && access(lp, R_OK) == 0) {
            g_game_handle = dlopen(lp, RTLD_NOW | RTLD_GLOBAL);
            if (!g_game_handle) {
                const char *err = dlerror();
                __android_log_print(ANDROID_LOG_ERROR, TAG, "dlopen(%s) failed: %s", lp, err ? err : "?");
                result = (*env)->NewStringUTF(env, err ? err : "dlopen failed");
            } else {
                __android_log_print(ANDROID_LOG_INFO, TAG, "Loaded on-device game library: %s", lp);
            }
        } else {
            /* Fall back to APK-bundled library in developer builds. */
            g_game_handle = dlopen("libDigimonRumbleArena.so", RTLD_NOW | RTLD_GLOBAL);
            if (!g_game_handle) {
                result = (*env)->NewStringUTF(env, "Game library not built yet. Open Setup in the launcher first.");
            }
        }
    }

    if (rt) (*env)->ReleaseStringUTFChars(env, jRuntimeDir, rt);
    if (lp) (*env)->ReleaseStringUTFChars(env, jLibPath, lp);
    return result;
}
