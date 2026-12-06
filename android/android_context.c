/*
 * android_context.c — getcontext/makecontext/swapcontext/setcontext for
 * bionic (aarch64), which ships the ucontext_t type but none of the
 * switching functions psx_fiber.c needs.
 *
 * Register save/restore covers the callee-saved set plus sp/pc and the
 * makecontext argument registers x0..x7, which is sufficient for the C ABI:
 * fibers only switch inside ordinary function calls, where caller-saved
 * registers are dead. Layout offsets are pinned by the _Static_asserts
 * below against bionic's ucontext_t so a header change cannot silently
 * corrupt context switching. Structure layout basis: musl (MIT).
 */
#include <ucontext.h>
#include <stddef.h>

_Static_assert(offsetof(ucontext_t, uc_link) == 8, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_stack.ss_sp) == 16, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_stack.ss_size) == 32, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_mcontext.regs[0]) == 184, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_mcontext.regs[30]) == 424, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_mcontext.sp) == 432, "ucontext layout drift");
_Static_assert(offsetof(ucontext_t, uc_mcontext.pc) == 440, "ucontext layout drift");

#define UC_REG0  184
#define UC_REG19 336
#define UC_REG29 416
#define UC_REG30 424
#define UC_SP    432
#define UC_PC    440

__attribute__((naked)) int getcontext(ucontext_t *ucp)
{
    __asm__ volatile(
        "mov x16, x0\n\t"
        "stp x19, x20, [x16, #336]\n\t"
        "stp x21, x22, [x16, #352]\n\t"
        "stp x23, x24, [x16, #368]\n\t"
        "stp x25, x26, [x16, #384]\n\t"
        "stp x27, x28, [x16, #400]\n\t"
        "stp x29, x30, [x16, #416]\n\t"
        "mov x17, sp\n\t"
        "str x17, [x16, #432]\n\t"
        "str x30, [x16, #440]\n\t"
        "str xzr, [x16, #184]\n\t"
        "mov x0, xzr\n\t"
        "ret\n"
    );
}

__attribute__((naked)) int setcontext(ucontext_t *ucp)
{
    __asm__ volatile(
        "mov x16, x0\n\t"
        "ldp x19, x20, [x16, #336]\n\t"
        "ldp x21, x22, [x16, #352]\n\t"
        "ldp x23, x24, [x16, #368]\n\t"
        "ldp x25, x26, [x16, #384]\n\t"
        "ldp x27, x28, [x16, #400]\n\t"
        "ldp x29, x30, [x16, #416]\n\t"
        "ldr x17, [x16, #432]\n\t"
        "mov sp, x17\n\t"
        "ldr x17, [x16, #440]\n\t"
        "ldp x0, x1, [x16, #184]\n\t"
        "ldp x2, x3, [x16, #192]\n\t"
        "ldp x4, x5, [x16, #208]\n\t"
        "ldp x6, x7, [x16, #224]\n\t"
        "br x17\n"
    );
}

__attribute__((naked)) int swapcontext(ucontext_t *oucp, ucontext_t *ucp)
{
    __asm__ volatile(
        "mov x16, x0\n\t"
        "mov x17, x1\n\t"
        "stp x19, x20, [x16, #336]\n\t"
        "stp x21, x22, [x16, #352]\n\t"
        "stp x23, x24, [x16, #368]\n\t"
        "stp x25, x26, [x16, #384]\n\t"
        "stp x27, x28, [x16, #400]\n\t"
        "stp x29, x30, [x16, #416]\n\t"
        "mov x2, sp\n\t"
        "str x2, [x16, #432]\n\t"
        "str x30, [x16, #440]\n\t"
        "mov x0, x17\n\t"
        "b setcontext\n"
    );
}

__attribute__((naked, visibility("hidden"))) void bionic_start_context(void)
{
    __asm__ volatile(
        "ldr x0, [sp], #16\n\t"
        "b setcontext\n"
    );
}

/* argc is limited to the five remaining argument registers; psx_fiber.c
 * passes exactly two (an entry pointer split into halves). */
__attribute__((naked)) void makecontext(ucontext_t *ucp, void (*func)(void), int argc, ...)
{
    __asm__ volatile(
        "mov x9, x0\n\t"
        "ldr x10, [x9, #32]\n\t"
        "ldr x11, [x9, #16]\n\t"
        "add x11, x11, x10\n\t"
        "bic x11, x11, #15\n\t"
        "ldr x12, [x9, #8]\n\t"
        "sub x11, x11, #16\n\t"
        "str x12, [x11]\n\t"
        "str x11, [x9, #432]\n\t"
        "str x1, [x9, #440]\n\t"
        "adrp x13, bionic_start_context\n\t"
        "add x13, x13, :lo12:bionic_start_context\n\t"
        "str x13, [x9, #424]\n\t"
        "str x3, [x9, #184]\n\t"
        "str x4, [x9, #192]\n\t"
        "str x5, [x9, #200]\n\t"
        "str x6, [x9, #208]\n\t"
        "str x7, [x9, #216]\n\t"
        "ret\n"
    );
}
