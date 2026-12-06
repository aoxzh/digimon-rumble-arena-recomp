cmake_minimum_required(VERSION 3.20)
project(DigimonRumbleArenaRecomp LANGUAGES C CXX)

set(PSXRECOMP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/third_party/psxrecomp" CACHE PATH
    "Path to patched psxrecomp checkout (run tools/dra_fetch_framework.py)")
if(NOT EXISTS "${PSXRECOMP_ROOT}/runtime/runtime.cmake")
    message(FATAL_ERROR
        "psxrecomp runtime is missing at ${PSXRECOMP_ROOT}/runtime/runtime.cmake.\n"
        "Run: python3 tools/dra_fetch_framework.py")
endif()

# Target region: jp (SLPS_033.57) or us (SLUS_014.04)
set(DRA_REGION "jp" CACHE STRING "Disc region to link: jp (SLPS_033.57) or us (SLUS_014.04)")
set_property(CACHE DRA_REGION PROPERTY STRINGS jp us)
if(DRA_REGION STREQUAL "us")
    set(DRA_BOOT_EXE "SLUS_014.04")
    set(DRA_WINDOW_TITLE "Digimon Rumble Arena Recomp")
else()
    set(DRA_BOOT_EXE "SLPS_033.57")
    set(DRA_WINDOW_TITLE "Digimon Rumble Arena Recomp — Digimon Tamers: Battle Evolution")
endif()

# Directory containing generated C from the player's own disc (never committed to git)
set(DRA_GENERATED_DIR "${CMAKE_CURRENT_SOURCE_DIR}/generated" CACHE PATH
    "Directory containing generated boot EXE C and static overlay C")
file(TO_CMAKE_PATH "${DRA_GENERATED_DIR}" _dra_gen_dir)

set(PSX_RECOMP_UI OFF CACHE BOOL "Desktop/Android launchers are external to the runtime" FORCE)
if(NOT EXISTS "${PSXRECOMP_ROOT}/lib/retcomm-rbengine/CMakeLists.txt")
    set(PSX_REWIND OFF CACHE BOOL "Rewind backend not checked out" FORCE)
endif()
include("${PSXRECOMP_ROOT}/runtime/runtime.cmake")

set(_dra_static_overlays "${_dra_gen_dir}/overlays_static.c")
if(EXISTS "${_dra_static_overlays}")
    set(_dra_overlay_arg GAME_OVERLAY_STATIC_C "${_dra_static_overlays}")
    message(STATUS "DigimonRumbleArenaRecomp: linking 13 static AOT overlays (${_dra_static_overlays})")
else()
    set(_dra_overlay_arg "")
    message(STATUS "DigimonRumbleArenaRecomp: no static overlays found at ${_dra_static_overlays} (will use runtime fallback)")
endif()

psxrecomp_add_game_runtime(psx-runtime
    PRELOADED_MODS_DIR "NONE"
    WINDOW_TITLE "${DRA_WINDOW_TITLE}"
    DEFAULT_GAME_CONFIG_PATH "game.toml"
    MAX_PLAYERS 2
    APP_ICON "${CMAKE_CURRENT_SOURCE_DIR}/tools/launcher_assets/icon.ico"
    ${_dra_overlay_arg}
    GEN_MARKER "${_dra_gen_dir}/${DRA_BOOT_EXE}_dispatch.c"
    GEN_FULL_GLOB "${_dra_gen_dir}/${DRA_BOOT_EXE}_full_*.c"
)

set_target_properties(psx-runtime PROPERTIES OUTPUT_NAME "DigimonRumbleArena")

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/game.toml")
    add_custom_command(TARGET psx-runtime POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${CMAKE_CURRENT_SOURCE_DIR}/game.toml"
            "$<TARGET_FILE_DIR:psx-runtime>/game.toml"
        COMMENT "Staging game.toml"
        VERBATIM)
endif()

if(ANDROID)
    target_sources(psx-runtime PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/android/android_context.c
        ${CMAKE_CURRENT_SOURCE_DIR}/android/android_main_shim.c
        ${CMAKE_CURRENT_SOURCE_DIR}/android/virtual_pad_jni.c
        ${CMAKE_CURRENT_SOURCE_DIR}/android/gl_stubs.c
    )
    target_compile_definitions(psx-runtime PRIVATE
        DRA_ANDROID_FILES_DIR="/data/user/0/com.aoxzh.digimonrumblearena/files"
    )
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/android/tools/ld-no-a53fix.sh" AND NOT CMAKE_HOST_WIN32)
        target_link_options(psx-runtime PRIVATE
            --ld-path=${CMAKE_CURRENT_SOURCE_DIR}/android/tools/ld-no-a53fix.sh
        )
    endif()
endif()
