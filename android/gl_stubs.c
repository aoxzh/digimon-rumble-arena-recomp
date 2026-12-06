/*
 * gl_stubs.c — Android GLES drivers do not export the desktop-GL entry
 * points the desktop GL renderer references. The GL renderer backend is
 * never selected on Android (game.toml pins renderer = "vulkan"), so these
 * only need to satisfy the linker. If a desktop-only path ever ran, it
 * would hit an intentional dead backend, not silently misrender.
 */
#include <GLES3/gl3.h>
void glReadBuffer(unsigned int mode) { (void)mode; }
void glGetTexImage(unsigned int target, int level, unsigned int format,
                   unsigned int type, void *pixels) {
    (void)target; (void)level; (void)format; (void)type; (void)pixels;
}
void glClearDepth(double depth) { (void)depth; }
