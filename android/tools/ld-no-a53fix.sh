#!/usr/bin/env bash
# Linker shim for the Android port: the NDK clang driver unconditionally appends
# --fix-cortex-a53-843419 when targeting aarch64-linux-android, and lld 19 has
# no --no- spelling to turn it off. The workaround parks 2-instruction stubs at
# the end of .text and redirects hot ADRP sites there; on the RK3566 (Cortex-A55
# — no A53 errata) that destroys i-cache locality: host_profile measured one
# stub burning 28% of the emulation thread's CPU inside the 8-byte island.
# Strip the flag and hand off to the real lld.
set -euo pipefail
LD="${PSX_NDK_LD:-$HOME/tools/android/android-ndk-r28b/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld}"
args=()
for a in "$@"; do
  [[ "$a" == "--fix-cortex-a53-843419" ]] && continue
  args+=("$a")
done
exec "$LD" "${args[@]}"
