/*
 * android_main_shim.c — runs when the game library is loaded, before SDL_main.
 *
 * 1. Parks the process in DRA_RUNTIME_DIR (where LauncherActivity stages
 *    game.toml, OpenBIOS, saves/, and the player's disc image).
 * 2. Disables per-frame forensic VRAM readback on Android (PSX_DISPLAY_RING=0).
 * 3. Runs a zero-overhead stall diagnostic watcher: if s_frame_count freezes
 *    for >=4 seconds mid-game, samples SDLThread's live ARM64 PC/LR via
 *    SIGUSR2 and logs the resolved symbol + PS1 IRQ/cycle/dirty-RAM state to
 *    logcat ("DraWatchdog") and runtime.log so freezes are immediately
 *    actionable.
 */
#define _GNU_SOURCE
#include <android/log.h>
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <ucontext.h>
#include <unistd.h>

#ifndef DRA_ANDROID_FILES_DIR
#define DRA_ANDROID_FILES_DIR "/data/user/0/com.aoxzh.digimonrumblearena/files/runtime"
#endif

extern uint64_t s_frame_count;
extern uint32_t i_stat;
extern uint32_t i_mask;
extern uint64_t g_dirty_ram_insns_run;
extern uint64_t g_vblank_raise_count;
extern uint64_t g_vblank_deliver_count;
extern uint64_t psx_get_cycle_count(void);
extern void psx_get_freeze_diag(uint64_t *total_checks, uint32_t *dispatch_count,
                                int *in_exception, int *post_exception_cooldown,
                                uint64_t *exception_entries,
                                uint64_t *exception_reentry_blocks);
extern pthread_t g_dra_sdl_thread;
extern int g_dra_sdl_thread_valid;

static volatile uint64_t g_sig_pc;
static volatile uint64_t g_sig_lr;
static volatile uint64_t g_sig_fp;
static volatile int g_sig_done;

static void dra_sigusr2_handler(int sig, siginfo_t *info, void *uctx)
{
    (void)sig; (void)info;
#if defined(__aarch64__)
    ucontext_t *uc = (ucontext_t *)uctx;
    if (uc) {
        g_sig_pc = (uint64_t)uc->uc_mcontext.pc;
        g_sig_lr = (uint64_t)uc->uc_mcontext.regs[30];
        g_sig_fp = (uint64_t)uc->uc_mcontext.regs[29];
    }
#else
    (void)uctx;
#endif
    __atomic_store_n(&g_sig_done, 1, __ATOMIC_RELEASE);
}

static void log_symbol(const char *label, uint64_t addr)
{
    Dl_info di;
    if (addr && dladdr((void *)(uintptr_t)addr, &di) && di.dli_sname) {
        uintptr_t off = (uintptr_t)addr - (uintptr_t)di.dli_saddr;
        __android_log_print(ANDROID_LOG_ERROR, "DraWatchdog",
                            "%s=0x%llx (%s+0x%lx)", label,
                            (unsigned long long)addr, di.dli_sname,
                            (unsigned long)off);
        printf("[DraWatchdog] %s=0x%llx (%s+0x%lx)\n", label,
               (unsigned long long)addr, di.dli_sname, (unsigned long)off);
    } else if (addr && dladdr((void *)(uintptr_t)addr, &di) && di.dli_fname) {
        uintptr_t off = (uintptr_t)addr - (uintptr_t)di.dli_fbase;
        __android_log_print(ANDROID_LOG_ERROR, "DraWatchdog",
                            "%s=0x%llx (%s+0x%lx)", label,
                            (unsigned long long)addr, di.dli_fname,
                            (unsigned long)off);
        printf("[DraWatchdog] %s=0x%llx (%s+0x%lx)\n", label,
               (unsigned long long)addr, di.dli_fname, (unsigned long)off);
    } else {
        __android_log_print(ANDROID_LOG_ERROR, "DraWatchdog",
                            "%s=0x%llx (unknown)", label,
                            (unsigned long long)addr);
        printf("[DraWatchdog] %s=0x%llx (unknown)\n", label,
               (unsigned long long)addr);
    }
}

static void *dra_watchdog_thread(void *arg)
{
    (void)arg;
    struct sigaction sa;
    sa.sa_sigaction = dra_sigusr2_handler;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGUSR2, &sa, NULL);

    uint64_t prev_frame = 0;
    int stalled_ticks = 0;
    int dumps = 0;

    for (;;) {
        sleep(2);
        uint64_t cur_frame = s_frame_count;
        if (cur_frame > 30 && cur_frame == prev_frame) {
            stalled_ticks++;
            if (stalled_ticks >= 2 && dumps < 5) {
                dumps++;
                uint64_t checks = 0, exc_ent = 0, exc_re = 0;
                uint32_t disp = 0;
                int in_exc = 0, cool = 0;
                psx_get_freeze_diag(&checks, &disp, &in_exc, &cool, &exc_ent, &exc_re);
                uint64_t cyc1 = psx_get_cycle_count();
                uint64_t dr1 = g_dirty_ram_insns_run;
                usleep(200000);
                uint64_t cyc2 = psx_get_cycle_count();
                uint64_t dr2 = g_dirty_ram_insns_run;

                __android_log_print(
                    ANDROID_LOG_ERROR, "DraWatchdog",
                    "STALL #%d frame=%llu cyc=%llu(+%llu) dirty=%llu(+%llu) "
                    "i_stat=0x%04x i_mask=0x%04x vb_raise=%llu vb_del=%llu "
                    "in_exc=%d exc=%llu reentry=%llu",
                    dumps, (unsigned long long)cur_frame,
                    (unsigned long long)cyc2, (unsigned long long)(cyc2 - cyc1),
                    (unsigned long long)dr2, (unsigned long long)(dr2 - dr1),
                    (unsigned)i_stat, (unsigned)i_mask,
                    (unsigned long long)g_vblank_raise_count,
                    (unsigned long long)g_vblank_deliver_count,
                    in_exc, (unsigned long long)exc_ent,
                    (unsigned long long)exc_re);
                printf("[DraWatchdog] STALL #%d frame=%llu cyc=%llu(+%llu) dirty=%llu(+%llu) "
                       "i_stat=0x%04x i_mask=0x%04x vb_raise=%llu vb_del=%llu "
                       "in_exc=%d exc=%llu reentry=%llu\n",
                       dumps, (unsigned long long)cur_frame,
                       (unsigned long long)cyc2, (unsigned long long)(cyc2 - cyc1),
                       (unsigned long long)dr2, (unsigned long long)(dr2 - dr1),
                       (unsigned)i_stat, (unsigned)i_mask,
                       (unsigned long long)g_vblank_raise_count,
                       (unsigned long long)g_vblank_deliver_count,
                       in_exc, (unsigned long long)exc_ent,
                       (unsigned long long)exc_re);

                if (__atomic_load_n(&g_dra_sdl_thread_valid, __ATOMIC_ACQUIRE)) {
                    for (int s = 0; s < 3; s++) {
                        __atomic_store_n(&g_sig_done, 0, __ATOMIC_RELEASE);
                        pthread_kill(g_dra_sdl_thread, SIGUSR2);
                        for (int w = 0; w < 50 && !__atomic_load_n(&g_sig_done, __ATOMIC_ACQUIRE); w++)
                            usleep(2000);
                        if (__atomic_load_n(&g_sig_done, __ATOMIC_ACQUIRE)) {
                            log_symbol("PC", g_sig_pc);
                            log_symbol("LR", g_sig_lr);
                        }
                        usleep(50000);
                    }
                }
                fflush(stdout);
            }
        } else {
            stalled_ticks = 0;
            dumps = 0;
        }
        prev_frame = cur_frame;
    }
    return NULL;
}

__attribute__((constructor)) static void dra_android_init(void)
{
    setenv("PSX_DISPLAY_RING", "0", 0);

    const char *env_dir = getenv("DRA_RUNTIME_DIR");
    if (env_dir && *env_dir && chdir(env_dir) == 0) {
        /* ok */
    } else if (chdir(DRA_ANDROID_FILES_DIR) != 0) {
        (void)chdir("/data/user/0/com.aoxzh.digimonrumblearena/files");
    }

    pthread_t th;
    if (pthread_create(&th, NULL, dra_watchdog_thread, NULL) == 0) {
        pthread_detach(th);
    }
}
