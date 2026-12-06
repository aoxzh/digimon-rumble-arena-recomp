/*
 * virtual_pad_jni.c — Android on-screen gamepad bridge.
 * Java overlay (com.aoxzh.digimonrumblearena.VirtualPadView) pushes one packed
 * 64-bit atomic state word per touch event; the runtime polls it via
 * psx_virtual_pad_poll(). Includes a short-tap press latch so fast taps between
 * frame polls are never dropped.
 */
#include <stdint.h>
#include <stdbool.h>
#include <pthread.h>
#include <jni.h>
#include <android/log.h>

#include "psx_virtual_pad.h"

#define VP_LOG(...) __android_log_print(ANDROID_LOG_INFO, "DraVPad", __VA_ARGS__)

static uint64_t g_vp_word;
static uint32_t g_vp_btn_latch;
static uint32_t g_vp_stick_latch;
static uint32_t g_vp_rumble_packed; /* low 8 bits = large motor, bits 8..15 = small motor */
pthread_t g_dra_sdl_thread;
int g_dra_sdl_thread_valid;

void psx_virtual_pad_set_rumble(uint8_t small_motor, uint8_t large_motor)
{
    if (!__atomic_load_n(&g_dra_sdl_thread_valid, __ATOMIC_RELAXED)) {
        g_dra_sdl_thread = pthread_self();
        __atomic_store_n(&g_dra_sdl_thread_valid, 1, __ATOMIC_RELEASE);
    }
    uint32_t v = (uint32_t)large_motor | ((uint32_t)small_motor << 8);
    __atomic_store_n(&g_vp_rumble_packed, v, __ATOMIC_RELAXED);
}

uint32_t psx_virtual_pad_get_rumble(void)
{
    return __atomic_load_n(&g_vp_rumble_packed, __ATOMIC_RELAXED);
}

#define VP_BUTTONS_MASK 0xFFFFull
#define VP_LX_SHIFT     16
#define VP_LY_SHIFT     24
#define VP_STICK_BIT    (1ull << 32)
#define VP_LIVE_BIT     (1ull << 33)

void psx_virtual_pad_submit(uint16_t buttons, int lx, int ly, int stick_active)
{
    uint64_t w = __atomic_load_n(&g_vp_word, __ATOMIC_RELAXED) & VP_LIVE_BIT;
    w |= (uint64_t)(buttons & 0xFFFFu);
    w |= (uint64_t)(lx & 0xFFu) << VP_LX_SHIFT;
    w |= (uint64_t)(ly & 0xFFu) << VP_LY_SHIFT;
    if (stick_active)
        w |= VP_STICK_BIT;
    __atomic_store_n(&g_vp_word, w, __ATOMIC_RELAXED);

    if (buttons & 0xFFFFu)
        __atomic_fetch_or(&g_vp_btn_latch, (uint32_t)(buttons & 0xFFFFu), __ATOMIC_RELAXED);
    if (stick_active)
        __atomic_store_n(&g_vp_stick_latch,
                         (uint32_t)(lx & 0xFFu) | ((uint32_t)(ly & 0xFFu) << 8) | 0x10000u,
                         __ATOMIC_RELAXED);
}

void psx_virtual_pad_set_live(int live)
{
    VP_LOG("set_live=%d", live);
    if (live) {
        __atomic_fetch_or(&g_vp_word, VP_LIVE_BIT, __ATOMIC_RELAXED);
    } else {
        __atomic_store_n(&g_vp_word, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&g_vp_btn_latch, 0, __ATOMIC_RELAXED);
        __atomic_store_n(&g_vp_stick_latch, 0, __ATOMIC_RELAXED);
    }
}

bool psx_virtual_pad_active(void)
{
    return (__atomic_load_n(&g_vp_word, __ATOMIC_RELAXED) & VP_LIVE_BIT) != 0;
}

bool psx_virtual_pad_poll(PsxVirtualPad* out, int consume)
{
    uint64_t w = __atomic_load_n(&g_vp_word, __ATOMIC_RELAXED);
    if (!(w & VP_LIVE_BIT))
        return false;
    uint32_t lb, ls;
    if (consume) {
        lb = __atomic_exchange_n(&g_vp_btn_latch, 0, __ATOMIC_RELAXED);
        ls = __atomic_exchange_n(&g_vp_stick_latch, 0, __ATOMIC_RELAXED);
    } else {
        lb = __atomic_load_n(&g_vp_btn_latch, __ATOMIC_RELAXED);
        ls = __atomic_load_n(&g_vp_stick_latch, __ATOMIC_RELAXED);
    }
    if (out) {
        out->buttons = (uint16_t)((w & VP_BUTTONS_MASK) | (lb & VP_BUTTONS_MASK));
        if (w & VP_STICK_BIT) {
            out->lx = (uint8_t)(w >> VP_LX_SHIFT);
            out->ly = (uint8_t)(w >> VP_LY_SHIFT);
            out->stick_active = true;
        } else if (ls & 0x10000u) {
            out->lx = (uint8_t)(ls & 0xFFu);
            out->ly = (uint8_t)((ls >> 8) & 0xFFu);
            out->stick_active = true;
        } else {
            out->lx = 0x80;
            out->ly = 0x80;
            out->stick_active = false;
        }
    }
    return true;
}

JNIEXPORT void JNICALL
Java_com_aoxzh_digimonrumblearena_VirtualPadView_nativeSubmit(
    JNIEnv* env, jclass clazz, jint buttons, jint lx, jint ly, jboolean stick_active)
{
    (void)env; (void)clazz;
    psx_virtual_pad_submit((uint16_t)buttons, lx, ly, stick_active != JNI_FALSE);
}

JNIEXPORT void JNICALL
Java_com_aoxzh_digimonrumblearena_VirtualPadView_nativeSetLive(
    JNIEnv* env, jclass clazz, jboolean live)
{
    (void)env; (void)clazz;
    psx_virtual_pad_set_live(live != JNI_FALSE);
}

JNIEXPORT jint JNICALL
Java_com_aoxzh_digimonrumblearena_VirtualPadView_nativePollRumble(
    JNIEnv* env, jclass clazz)
{
    (void)env; (void)clazz;
    return (jint)psx_virtual_pad_get_rumble();
}
