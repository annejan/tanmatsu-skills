# Scaffold: repository, build and configuration

How to stand up the project for one port: which sibling to copy, the layout,
how to change an unmodified engine from outside, the riscv32-esp-elf traps,
engine statics in PSRAM, the sdkconfig keys to check on day one, the BSP
version, the partition and size limits, and the Makefile targets. Read it
before `git init`, and again at the first compile error, the first link error
and the first size error. USB ids, flashing rules, the display, audio and input
APIs and the metadata schema are in the base `tanmatsu` skill and are not
repeated here. All six ports, and Supaplex (tanmatsu-supaplex), build with
ESP-IDF v6.0.2 (`IDF_VERSION` in each `Makefile`, the same version as the CI
container) and its riscv32-esp-elf GCC 15.2.0.

## First build, in order

1. **Pick the sibling and check what is published.** Use the table in the next section. When the sibling is a local checkout, run `git status --short` and `git log @{u}..HEAD --oneline` in it and say in your notes what you copied that is not pushed. A fresh clone does not have those changes.
2. **Copy the scaffold in one command.** The file list is in the next section. Duke3D and Shadow Warrior each copied the scaffold in one command, which took 1 to 3 minutes. Then replace the shared pieces from the section "Best copy of each shared piece".
3. **`git init`, then add the engine as a pinned submodule** at `components/<engine>/<upstream>/`. For a submodule that a sibling already has, `git submodule add --reference <sibling>/.git/modules/<path> <url> <path>` needs no download.
4. **Rename everything from the old port.** Slug and title in `Makefile`, the `<X>_RELEASE` macro (`Makefile`, top `CMakeLists.txt`, code), the component name in `main/CMakeLists.txt`, the archive and scheme names in `linker.lf`, `metadata/metadata.json`, task names, the data folder, `README.md`, `REUSE.toml`, the CI artefact names. Then `git grep -i <old name>`. Reason: the published System Shock port still starts a stall-watch task named `ra-watch`, a name from the Red Alert port (tanmatsu-shockolate: components/shockolate/port/crashlog.c). The slug is reverse DNS, `com.<owner>.<game>` in lower case, for example `com.annejan.shadowwarrior`. The same string is the AppFS id (`APP_SLUG` in the `Makefile`), the folder `/int/apps/<slug>` (`APP_DIR`) and the app's folder in the app repository. Keep it to 47 bytes: badgelink refuses a longer slug (badgelink/tools/badgelink.py, the check of the slug argument). The app repository validator does not check the slug.
   The copied port files carry the old macro too: tanmatsu-devilutionx found
   `SUPAPLEX_RELEASE` inside `crashlog.c` by hand. `git grep -n <OLD>_RELEASE`
   catches it. tanmatsu-fallout missed it: its `crashlog.c` and `crashlog.h`
   tested `DVX_RELEASE` from the Diablo port while the build defines
   `FO_RELEASE`, so release 0.1.0 kept the crash record and the 30 s stall
   detector (fixed in 0.1.1, 706470d).
   **Wire the copied diagnostics before the first install.** Call
   `crashlog_watch()`, and `crashlog_progress()` from the event pump and at
   the end of each frame. A copied stall detector that nobody feeds restarts
   a healthy game 30 s after the start, and its dump looks like a real hang:
   one playtest round lost in tanmatsu-devilutionx (`symptoms/2-boot-loop.md`).
5. **Audit `sdkconfigs/` against the table below, then delete every generated `sdkconfig_*`.** An existing `sdkconfig_<device>` wins over the fragments.
6. **Write `components/<engine>/CMakeLists.txt`.** Source list from upstream's own build files, engine options per source file, the prefix header, `LDFRAGMENTS linker.lf`, the `--wrap` list.
7. **Write `linker.lf`** with the new archive name and the exceptions (section "Engine statics in PSRAM").
8. **Build the debug variant with a filter**, so that a build costs a few lines of context: `make build DEVICE=tanmatsu 2>&1 | grep -E "error:|undefined reference|FAILED:|region .* overflowed|binary size"`. Expect compile errors first (see the toolchain table), then undefined references (that list is the platform layer still to write), then the size line.
   For the first build of a new engine, let ninja go on past errors and list
   each one once: `ninja -C build/tanmatsu -k 0 2>&1 | grep 'error:' | sort -u`.
   tanmatsu-devilutionx's first link took two rounds this way.
9. **Build the release variant too**: `make build DEVICE=tanmatsu RELEASE=1`. Both must link before anything goes to the badge.
10. **Read the size line.** `application.bin binary size 0x... bytes. Smallest app partition is 0x200000 bytes.` Write down the bytes free.
11. **Check the placement in `build/tanmatsu/application.map`.** `.ext_ram.bss` must have the engine's megabytes. The audio block must be at an internal address. In a Duke3D debug build: `.ext_ram.bss` at 0x48000000, about 3 MB (0x2f87d8); the 2 KB `block` of `audio.c` at an internal address 0x4ff2xxxx, not 0x48xxxxxx. The exact address changes from build to build.
12. **Check `"bsp_version": 2`** in `metadata/metadata.json` against the `badge-bsp` pin.
13. **Stop here.** Installing needs the badge: follow `references/shared-badge.md` of this skill and the base `tanmatsu` skill.

## Start from the newest sibling, not from the template

Copy the scaffold from the newest sibling. Then swap in the best copy of each shared piece from the table in the next section. Do not fill in the template. The newest sibling does not have the best copy of every piece: tanmatsu-shadowwarrior has neither the best crash path nor the best `badge_hid`. Reason for copying: a sibling already has the release variant, the PSRAM linker fragment, the SD log, the crash path, the USB input and the sdkconfig changes. Duke3D (copied from Descent) and Shadow Warrior (copied from Duke3D) were the first ports that played on their first boot, because the copy carried what the earlier ports had learned on the badge. Supaplex, a seventh port by the same process, took its scaffold from Shadow Warrior and the pieces from the table in the next section. By the Supaplex session's own clock it started on the badge 36 minutes after the first prompt about it (session log, `choosing.md`). The four earlier ports each needed 8 to 18 minutes of crash work between the first start with data and the first play. Copying also saves the writing: OpenLara's lead wrote its display, audio and engine glue in about 5 minutes, and Red Alert's lead wrote its port layer in about 7 minutes and needed 7 more for build fixes. Duke3D copied its whole port layer in 1 to 3 minutes. Shadow Warrior copied the display, audio task, SD log, crash log and USB mouse code as fast, and wrote its engine layer new (delegation.md).

| Engine | Scaffold from | Platform layer from |
|---|---|---|
| C engine with its own platform files (Build engine, id Software engines): replace those files | tanmatsu-shadowwarrior | tanmatsu-shadowwarrior: `components/shadowwarrior/port/` |
| SDL 1.2, C | tanmatsu-shadowwarrior | tanmatsu-duke3d: `components/duke3d/shim/` (SDL 1.2 headers) and `port/sdl12_*.c` |
| SDL 1.2, C++ | tanmatsu-shadowwarrior | tanmatsu-descent: `components/dxx/shim/`, `port/sdl12_*.c`, `port/dxx_prefix.h` |
| SDL2 | tanmatsu-shadowwarrior | tanmatsu-shockolate: `components/shockolate/shim/SDL.h`, `port/sdl_*.c` |
| C++ engine with OpenAL sound | tanmatsu-shadowwarrior | tanmatsu-redalert: `components/vanillaconquer/shim/`, `port/minial.cpp` |

For an engine with its own platform files, take the list of those files from upstream's own build files, leave them out of the source list, and write one file in `port/` for each, with the same functions. Shadow Warrior leaves out jfbuild's `sdlayer2.c` and `startwin_stub.c`, and `port/sw_layer.c` and `port/sw_input.c` take their place (tanmatsu-shadowwarrior: components/shadowwarrior/CMakeLists.txt, header comment). OpenSupaplex is the same case: `port/sp_*.c` and `.h` (about 1,700 lines) take the place of its `sdl2/` and `sdl_common/` files, with the same functions, and the engine stays unchanged (tanmatsu-supaplex: components/opensupaplex/CMakeLists.txt, header comment). For an id Software engine the list is the files of one upstream platform, such as Doom's `i_*.c` or Quake's `sys_*`, `vid_*`, `snd_*`, `in_*` and `cd_*` files. No port has done an id Software engine yet. An engine that picks its platform from a static array of `extern` bootstraps needs no patch for this: leave its SDL file out and define the symbol it already looks for. dethrace's `harness.c` lists `SDL1_bootstrap`, `SDL2_bootstrap` and `SDL3_bootstrap` (dethrace-labs/dethrace `src/harness/harness.c:24-38`, 74cc647); tanmatsu-dethrace defines `SDL2_bootstrap` in `components/dethrace/port/dr_platform.c` with `sdl2.c` left out (4b1236d).

The scaffold comes from tanmatsu-shadowwarrior in every row because its patch function has the most guards. Its published `sdkconfigs/general` has the LP RAM line (0f0d4c6). Its `Makefile` has no `install-sd` target: take that from tanmatsu-descent (section "Makefile targets").

Files to copy: `Makefile`, `CMakeLists.txt`, `.gitignore`, `esp_idf_project_configuration.json`, `dependencies.lock`, `partition_tables/`, `sdkconfigs/`, `.github/`, `metadata/`, `REUSE.toml`, `LICENSE`, `LICENSES/`, `main/`, `components/badge_hid/`, `components/adlmidi/` (not its submodule folder), and the engine component's `CMakeLists.txt`, `linker.lf` and `port/` as the model. On the same machine also copy the git-ignored `badgelink/` folder and the one-line `.IDF_PATH` file: no clone, no Python set-up. The copies of the shared pieces that come with the scaffold carry bugs that another sibling has fixed: replace them from the next section.

## Best copy of each shared piece

**Or pin the port kit instead of copying.** annejan/tanmatsu-port-kit
(https://github.com/annejan/tanmatsu-port-kit, 6017341) holds one copy of
the display path (refresh flip, stride, mailbox), audio output, the ring
that measures the codec's rate, badge_hid with the right button names, the
SD log, the crash record and the profiler, as ESP-IDF components split by
licence, and `port-kit.mk` with the badgelink targets and a flash guard.
Add it as a submodule and `EXTRA_COMPONENT_DIRS`; its `examples/minimal`
builds with ESP-IDF v6.0.2. tanmatsu-dethrace was the first port to use
it: it pins f4ace9c and takes `tpk_display`, `tpk_audio`, `tpk_badge_hid`,
`tpk_sdlog`, `tpk_crashlog` and `tpk_profiler`, and its version 0.1.0
plays on the badge. What it found: `tpk_display` takes RGB565 pictures
only, with no L8 path, so an 8-bit engine converts on the CPU
(`components/tpk_display/include/tpk_display.h`; tanmatsu-dethrace
`components/dethrace/port/dr_platform.c`, 4b1236d). The kit's
`examples/minimal/sdkconfigs/tanmatsu` lacks
`CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY`,
`CONFIG_SPIRAM_ALLOW_STACK_EXTERNAL_MEMORY` and
`CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL`: add them from the audit table below
(tanmatsu-dethrace `sdkconfigs/tanmatsu`). Tell the skill what else breaks. The table below
stays the source for what the kit does not have (the PPA L8 driver, USB
glue, adlmidi, the "game data not found" screen).

No sibling has the best copy of every piece. Each port copied a piece at another moment, and the fixes went from session to session as messages. Copy the scaffold, then replace each piece below. Every source in the "Copy from" column is published. `port/` is short for `components/<engine>/port/` of that repository.

An app that contains a GPL file must be released under the GPL as a whole. For a port under a permissive licence, take the MIT, BSD or CC0 copy where the table gives one, or write the piece again.

| Piece | Copy from (published) | Edits after the copy | Licence of the file |
|---|---|---|---|
| `components/badge_hid/` | tanmatsu-descent: `components/badge_hid/`, five files (198c234). It has the unplug fix (2d835f8) and both shutdown fixes of tanmatsu-lara (4c9d616): the HID event queue is not deleted, and the device callback reads its handle once. tanmatsu-supaplex (0e458a6) has the same code. | None for the fixes. Keep `BADGE_HID_NO_NAVIGATION` only when the game polls the mouse and the pad itself. | `badge_hid_host.c` and `.h`: Unlicense OR CC0-1.0. `badge_hid_drivers.c` and `.h`: MIT. |
| USB glue around it | Mouse and gamepad: tanmatsu-descent: `port/usb_hid.c`, `usb_hid.h` (198c234). Its `usb_hid_stop()` turns the port power off only when `badge_hid_deinit()` returns `ESP_OK`, as tanmatsu-lara: `main/main.cpp`, `app_main()` (4c9d616). Tested on the badge: a quit with a USB mouse plugged in goes back to the launcher (198c234, commit message). Mouse only: tanmatsu-duke3d: `port/usb_mouse.c` (e571d6a). | Replace the four `SDL_HAT_*` values for an engine without SDL. | GPL-3.0-or-later |
| `components/adlmidi/` | tanmatsu-descent: `components/adlmidi/` (3ec8053), with the libADLMIDI submodule at 117a2d7. tanmatsu-duke3d, tanmatsu-shadowwarrior and tanmatsu-shockolate (63c074e) have the same files. | Set `ADLMIDI_BANKS` and the other build properties before `project()` (see `audio.md`). Add the submodule with `--reference`. | Glue: MIT. libADLMIDI: GPL-3.0-or-later AND GPL-2.0-or-later AND LGPL-2.1-or-later AND MIT AND BSL-1.0, so an app that links it is GPL-3.0-or-later. |
| Music wrapper | tanmatsu-duke3d: `port/music_tanmatsu.cpp`, `music_tanmatsu.h` (9bae467). Engine-neutral C API. | Change `bank` and the release macro. It needs `AUDIO_SAMPLE_RATE` from `audio.h` and an even frame count. | GPL-3.0-or-later |
| `components/esp_driver_ppa/` (L8 colour table) | tanmatsu-descent: `components/esp_driver_ppa/` (3ec8053). Call: `port/sdl12_video.c`, `SDL_UpperBlit()`. | Keep the 256-entry table in internal RAM (`DRAM_ATTR`): the driver can load it from its interrupt. Descent passes a heap block. Add `LICENSES/Apache-2.0.txt` and a `REUSE.toml` entry. Force a CMake reconfigure after adding the folder. Copy the driver again when `IDF_VERSION` changes. | Apache-2.0 |
| `display.c`, present path | tanmatsu-duke3d: `port/display.c`, `display.h` (9bae467): 1/16 scale steps, pixel aspect, timer sleep. 8-bit frames up to 320x240: `port/sdl12_video.c`, `present()` and `convert()` (e571d6a). | Rename the present task (`duke-present`). Sharp text over a scaled picture: add `compose_overlay()` from tanmatsu-lara: `main/display.c` (f15b3e5). To run a PPA L8 pass on core 1 during the flip wait, give the present request a callback and an argument. The present task calls it before the flip wait, and the callback gives a semaphore when it has read the frame (tanmatsu-shockolate: `port/display.c`, `display_present_render_async()`; 4997e4c). | `display.c`, `display.h`: MIT. `sdl12_video.c`: GPL-3.0-or-later. Lara's `display.c`: BSD-2-Clause. |
| Flip on the panel's refresh | tanmatsu-devilutionx: `components/devilutionx/port/panel_refresh.c` (1e1e891). Replaces the fixed 16.8 ms settle wait of every older `display.c`: 33-34 to 40-41 fps at 640x480 on the badge. | Wrap `esp_lcd_dpi_panel_register_event_callbacks` in the component's link options; take the semaphore before the PPA writes the old buffer (`display.md`, "Past the ceiling"). | MIT |
| `audio.c` | tanmatsu-duke3d: `port/audio.c`, `audio.h` (9bae467). | Rename the task (`duke-audio`). When upstream has an `audio.h`, rename the files too (`audio.md`; tanmatsu-supaplex: `audio_out.c`, 0e458a6). Stack: 4096 for a small mixer, 12288 with libADLMIDI or stb_vorbis, 16384 with the engine's mixer and decoders. `AUDIO_SAMPLE_RATE` stays 44100 unless the engine has one fixed rate. Add `audio (default)` to the engine's `linker.lf` and check `.bss.block` in the map. | BSD-2-Clause |
| `sdlog.c` | tanmatsu-duke3d: `port/sdlog.c`, `sdlog.h` (fcb608c): file lock, `sdlog_flush()`, the console seen at start. | Replace the fsync condition. Set `unsynced = true` after each write, and fsync when `unsynced && (sync \|\| stopping \|\| now - last_sync >= pdMS_TO_TICKS(2000))`. That form is in tanmatsu-redalert: `port/sdlog.c` (60c5825). | BSD-2-Clause |
| Crash handler, panic wrapper, return to launcher | Crash: tanmatsu-descent: `port/crashlog.c`, `crashlog.h`, and the `crashlog_pending()` block at the top of `app_main()` in `main/main.c` (3162f4d): two-run report with stack words. Smallest: tanmatsu-lara: `main/crash.c` (4c9d616). Exit: tanmatsu-duke3d: `port/duke_tanmatsu.c`, `__wrap_exit()` and `duke_tanmatsu_quit()` (e571d6a). | Protect the release build. Four of the six ports, and Supaplex, link the panic wrapper only in debug builds; tanmatsu-lara (`main/CMakeLists.txt`) and tanmatsu-redalert (60c5825) link it in every build. Either move `-Wl,--wrap=esp_panic_handler` out of `if(NOT <X>_RELEASE)` and drop the release stubs in `crashlog.h`, or check the reset reason at the top of `app_main()` in every build: on `ESP_RST_PANIC`, `ESP_RST_INT_WDT`, `ESP_RST_TASK_WDT` or `ESP_RST_WDT`, call `bsp_device_restart_to_launcher()` (tanmatsu-shockolate 57ff7ff). Call `crashlog_watch()` for the stall detector: Descent never calls it. Call `crashlog_progress()` from the event pump, not from the present call (`diagnostics.md`). Before `bsp_device_restart_to_launcher()`, stop the audio and wait for the last picture (`display.md`; tanmatsu-supaplex efae91c). Not the duke3d or shadowwarrior `crashlog.c`: their handler clears the app slot, so the record is likely lost. | Descent's `crashlog.c` and `duke_tanmatsu.c`: GPL-3.0-or-later. Lara's `crash.c`: BSD-2-Clause. |
| Heartbeat line | tanmatsu-fallout: `components/fallout_port/port/fo_tanmatsu.cpp`, `heartbeat_task()` (`:195-217`) and `alloc_failed()` (`:150-168`), a2c5c46. The heartbeat logs free sizes only and fsyncs the log and `stdout`; `alloc_failed()` logs at most 5 lines a second. | Drop the file-call line from the heartbeat. Not Duke3D's `heartbeat_task()` (tanmatsu-duke3d: `port/duke_tanmatsu.c:86-99`, e571d6a): it calls `heap_caps_get_largest_free_block()` every 2 s (`diagnostics.md`, "The SD log", bullet "Log a heartbeat every 2 s"). tanmatsu-snes took those calls out of its copy (a394517). Log `esp_app_get_elf_sha256()` once at start as the build stamp (`diagnostics.md`). | MIT |
| SD read speed-up | Engine reads with stdio: tanmatsu-lara: `main/fastread.c`, `__wrap_fread()`, and the `--wrap=fread` line in `main/CMakeLists.txt` (4c9d616). Engine reads with `lseek()` and `read()`: tanmatsu-shadowwarrior: `port/sw_engine.c`, `sw_tanmatsu_grp_read()`, one window for each open archive (11e5f4c). | Window: send the engine's archive reads to it with a patch, and drop the engine's seek before each read (tanmatsu-duke3d fcb608c). Add tanmatsu-redalert's `port/filepool.c` and `port/dircache.c` (1d1ff4c, 08cb968) when the engine opens one archive again and again or probes many missing files. | `fastread.c`: BSD-2-Clause. `sw_engine.c`, `filepool.c`, `dircache.c`: GPL-3.0-or-later. |
| `mount_sd_card()` with retries | tanmatsu-lara: `main/main.cpp`, `mount_sd_card()` (4c9d616): `bsp_storage_mount()` 3 times, 300 ms apart. tanmatsu-shadowwarrior: `main/main.c` has the same function (11e5f4c). | Set the mount path. When the engine keeps more than 10 files open, add your own files to the count and call `bsp_storage_mount_advanced(BSP_STORAGE_TYPE_SDCARD, "/sd", N, false)` (tanmatsu-shockolate: `main/main.c`, `SD_MAX_FILES`, 89cff77). | Lara: BSD-2-Clause. Shadow Warrior: GPL-3.0-or-later. |
| "Game data not found" screen | tanmatsu-shadowwarrior: `main/main.c`, `screen_begin()`, `screen_end()`, `show_screen()`, `fatal_message()` (11e5f4c). It closes on a key press only, never on a release or a mouse event. `choose_game()` when the card has more than one data set. | Name the folder as the user sees it on the card (`/<game>`, not `/sd/<game>`), as `SW_FOLDER` does. Stop the input drain task before the screen reads the BSP queue (`sw_input_stop()`). Pass `fatal_message` to the game for late engine errors. Not the copy in tanmatsu-shockolate: it closes on a key release. tanmatsu-redalert fixed its copy in 8c62ae8. | GPL-3.0-or-later. Permissive: tanmatsu-lara: `main/main.cpp`, `show_error_screen()` and `wait_for_esc()` (4c9d616), BSD-2-Clause. |
| SDL 1.2 shim | C: tanmatsu-duke3d: `components/duke3d/shim/` and `port/sdl12_core.c`, `sdl12_events.c`, `sdl12_video.c`, `sdl12_audio.c` (e571d6a): drain task, Fn layer, modifier masking. C++: tanmatsu-descent: `components/dxx/shim/`, `port/sdl12_*.c`, `port/dxx_prefix.h` (d123826). | From tanmatsu-descent take the joystick (`port/sdl12_events.c`, `SDL_JoystickOpen()`, `pump_pad()`) and the PPA L8 blit (`port/sdl12_video.c`, `SDL_UpperBlit()`) when the game needs them. Choose `fn_keys[]` from the new game's default keys. Set `pixel_aspect_of()` for each of its modes. | `shim/`: Zlib (from sdl12-compat). `port/sdl12_*.c`: GPL-3.0-or-later. |
| SDL2 shim | tanmatsu-shockolate: `components/shockolate/shim/SDL.h`, `SDL_mixer.h`, `SDL_scancode.h`, and `port/sdl_audio.c`, `sdl_input.c`, `sdl_system.c`, `sdl_video.c` (da86dde). | Add `(default)` entries for the port files to `linker.lf`: the published fragment has none, so the audio block is in PSRAM. `sdl_video.c` copies 8-bit frames with the GDMA and converts them with the PPA L8 blend on core 1 (63c074e, 4997e4c). It needs `components/esp_driver_ppa/` and System Shock's `port/display.c` with it (see `display.md`). Add a drain task for the BSP queue (tanmatsu-shadowwarrior: `port/sw_input.c`, `drain_task()`). | `shim/`: Zlib. `port/sdl_*.c`: GPL-3.0-or-later. |

## Layout

The five submodule ports share this layout, and all six share the top level. `project(application)` makes the image `build/<device>/application.bin` in each.

```
Makefile  CMakeLists.txt  dependencies.lock  README.md
sdkconfigs/{general,tanmatsu,release}   (drop the siblings' konsool)
partition_tables/16M.csv
main/                      main.c, CMakeLists.txt, idf_component.yml
components/<engine>/
    CMakeLists.txt         source lists, patches, options, wraps
    linker.lf              engine .bss and COMMON to PSRAM
    <upstream>/            git submodule, never edited
    port/                  the platform layer and the prefix header
    shim/                  stand-in headers (SDL.h, al.h), when needed
components/badge_hid/      USB HID host
components/adlmidi/        OPL3 music synth, when the game has MIDI music
metadata/                  metadata.json, icon16.png, icon32.png, icon64.png, LICENSE
LICENSE  LICENSES/  REUSE.toml  .github/workflows/build.yml
```

- `sdkconfigs/tanmatsu` and `sdkconfigs/konsool` differ in one line: `CONFIG_BSP_TARGET_TANMATSU=y` against `CONFIG_BSP_TARGET_KONSOOL=y`. A new port can leave out `sdkconfigs/konsool`: badge.team will not make a Konsool until the ESP32-P4X is stable (the human, 2026-12-09; `release.md`).
- tanmatsu-lara does not follow this layout: no submodule, no `port/`, no `release` fragment. It holds a copy of the engine in `components/openlara/` and edits it in place (1163 lines added and 162 removed in 15 engine files, plus the dr_mp3 decoder added; `git diff --stat d53dabc HEAD -- components/openlara/src`), with the platform layer in `main/`. Do not copy that shape: every upstream update becomes a hand merge.

## The engine stays unmodified: ways to change it from outside

Never edit a file under the submodule. Reason: `git -C components/<engine>/<upstream> status` stays clean, an upstream update is a new pin, and every change is one readable entry in `CMakeLists.txt`.

| Way | Use it for | Model |
|---|---|---|
| Find-and-replace at configure time | One line inside an upstream function | tanmatsu-shadowwarrior: components/shadowwarrior/CMakeLists.txt, `sw_patched_copy()`. Shorter: tanmatsu-duke3d, `duke_patched_copy()`; tanmatsu-descent, `dxx_patched_copy()` |
| `-Wl,--wrap=<symbol>` | A whole function, of the engine or of libc | tanmatsu-duke3d: components/duke3d/CMakeLists.txt, the `foreach(sym exit fopen open ...)` loop; `__wrap_*` in port/duke_tanmatsu.c |
| Force-included prefix header, shim headers | Types, macros, declarations; a whole library such as SDL | tanmatsu-duke3d: port/duke_prefix.h and shim/; tanmatsu-redalert: port/vc_prefix.h, shim/al.h |

**Find-and-replace patches.** The function reads the upstream file, replaces each text pair, writes the copy to `${CMAKE_CURRENT_BINARY_DIR}/generated/`, and the source list names the copy.

- **A missing anchor stops the configure step** with `"<file> changed upstream: "<text>" is gone"`. That is the point: an upstream update cannot drop a patch without a message.
- **A repeated anchor does not stop it.** `string(REPLACE)` changes every occurrence, and none of the three functions checks the count. Count first with `grep -cF '<text>' <file>` and make the anchor longer until the count is 1. tanmatsu-keen's `cg_patched_copy()` checks it: a text found twice stops the configure step, unless the text starts with `@ALL@`, which replaces every one (`components/commandergenius/CMakeLists.txt:51-107`, 9364174).
- **No semicolon in a text.** CMake splits a list at a semicolon, so one pair becomes three arguments. The first Duke3D configure failed on this. `sw_patched_copy()` stops when the argument count is odd. Anchor on the part of the statement before the semicolon. To patch in whole C statements, write a placeholder and turn it into `;` inside the function: `cg_patched_copy()` takes `@SEMI@`. Two semicolons pass the odd-count check and shift every pair after them, so the error then names a text that is not at fault. Or put the code in macros in a port header and patch in only the macro names: tanmatsu-dethrace's `DR_P2_BEGIN` and `DR_P2_END` (`components/dethrace/port/dr_p2_addr.h`; the `zb8p2ulb.c` patch in `components/dethrace/CMakeLists.txt`, 833223c).
- **Square brackets only in pairs**, for the same reason.
- **One line for each text.** Some upstream files have DOS line ends.
- **One call for each file, with all its pairs.** `sw_patched_copy()` stops on a second call for the same file.
- **Return early when `CMAKE_BUILD_EARLY_EXPANSION` is set.** ESP-IDF reads the component file twice; the first pass must make nothing.
- **Write to `<name>.new`, then `configure_file(... COPYONLY)`.** Otherwise every configure step compiles the copy again.
- **Keep the folders in the generated path** when two upstream files share a name (`src/config.c` and `jfbuild/src/config.c` in Shadow Warrior).
- **Give the copy `-iquote <original folder>`.** It sits in another folder and no longer finds its sibling headers. Use `-iquote`, not `-I`: Duke3D's audiolib folder has an `assert.h` of its own.
- **Declare what a patch calls in the prefix header.**

**Linker wrap.** Add `target_link_libraries(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=<symbol>")` and define `__wrap_<symbol>`; call `__real_<symbol>` for the original.

- **`--wrap` only redirects calls from other object files.** A call inside the object file that defines the function still reaches the original. System Shock had to wrap a second function because it calls the first one inside the same source file, and had to wrap five init functions because the loops they install are only reached through a pointer set in the same file (tanmatsu-shockolate: components/shockolate/port/fastmath.c and port/fastmap.c, header comments; 4997e4c and da86dde).
- **A C++ function is wrapped by its mangled name**: `-Wl,--wrap=_Z12Init_Networkv` (tanmatsu-redalert: components/vanillaconquer/CMakeLists.txt).
- **The set that System Shock, Duke3D and Shadow Warrior wrap for an engine that opens files by relative path**: `exit fopen open opendir stat access unlink remove rename mkdir`. Red Alert wraps a smaller set plus `Resolve_File`. Descent wraps only `exit` and goes through PhysFS. The badge has no working directory, and `exit()` must go back to the launcher.

**Prefix and shim headers.** `-include <port>/<x>_prefix.h` in the options of the upstream sources.

- **Keep the prefix header small.** In Shadow Warrior it includes nothing, because upstream's own headers set feature macros that must come before the first libc header (tanmatsu-shadowwarrior: port/sw_prefix.h, header comment).
- **A shim header declares only what the engine uses**, with the library's names and values, and `port/` implements it. Red Alert's `shim/al.h` plus `port/minial.cpp` let upstream's two OpenAL backends build unchanged.
- **An SDL2 engine that needs exact blits (colour key, per-pixel alpha, scaled, 32-bit ARGB): compile SDL 2's own surface code, write the rest.** Commander Genius builds SDL 2.32.10's `video/SDL_surface.c`, `SDL_pixels.c`, `SDL_blit*.c`, `SDL_fillrect.c`, `SDL_stretch.c`, `SDL_RLEaccel.c`, `SDL_bmp.c`, `file/SDL_rwops.c` and `stdlib/` from a submodule, 226 KB at `-O2` before gc, under its own `SDL_config.h`; `port/sdl2_*.c` has the renderer, window, events, threads, timer and `Mix_*` (tanmatsu-keen `components/commandergenius/CMakeLists.txt:286-318`, `sdl_srcs`, 9364174). Fallout's hand-written `sdl2_video.c` did not cover those blits. Compile SDL's sources with `-DDYNAPI_NEEDS_DLOPEN` and no `HAVE_DLOPEN`: that turns the dynamic API off. `SDL_config.h` cannot, because `SDL_internal.h` includes `dynapi/SDL_dynapi.h` first (`src/SDL_internal.h:47-55`), and `SDL_DYNAMIC_API` defined anywhere is an `#error` (`src/dynapi/SDL_dynapi.h:38-40`, `:68-69`; tanmatsu-keen `CMakeLists.txt:386-388`).
- **Keep upstream folders out of `INCLUDE_DIRS`** when they hold names such as `config.h`, `types.h` or `cache.h`. Pass them per source file as `-iquote`, so that ESP-IDF's headers cannot pick them up (tanmatsu-shadowwarrior: CMakeLists.txt, `upstream_include_dirs`).
- **Two headers with the same include guard**: include the system one first, then `#undef` the guard. Red Alert does this for `LIST_H` and `QUEUE_H`, which the engine and FreeRTOS both use (port/vc_prefix.h).

**Two more ways, from other P4 ports.**

- **Override a hot global with a definition of your own.** Under
  `-fcommon` an engine's uninitialised global is a tentative definition. A
  port file that defines the same name with an initialiser wins, the linker
  says so ("definition of asm1 overriding common"), and the variable lives
  where the port file's `.bss` lives: internal RAM, while the fragment sends
  the engine archive to PSRAM. Sizes must match the engine's. esp_duke moved
  ten per-pixel globals of the Build engine this way, about 4.9 KB
  (raoulh/esp_duke `components/duke_platform/esp_hot_globals.c:6-59`; the
  gain is in `storage-memory.md`). esp_duke keeps the file in a separate
  component that `linker.lf` does not map. In the layout above `port/` is
  part of the engine's archive: add the new file to `linker.lf` as
  `<file> (default)`, or its `.bss` goes to PSRAM with the engine
  (tanmatsu-duke3d: components/duke3d/linker.lf). Check with `nm`: the
  symbols must be at 0x4ff..., not 0x48....
- **Replace a whole source file, never a header.** The Jin Yong port builds
  an overlay `.cc` in place of the upstream file of the same name. An
  overlaid header is a trap: quoted includes resolve from the including
  file's folder first, so upstream files that were not overlaid still see
  the old header. Two layouts of one class, no link error, random crashes. The playbook allows a header overlay only once no file left in upstream includes it
  (Octo-o-o-o/m5stack_tab5_jinyong `docs/HANDHELD_PORT_PLAYBOOK.md:457-461`,
  `firmware/game/components/hojy_core/CMakeLists.txt:4-29`). esp_duke
  forked `draw.c` the same way, as `duke_draw.c`, to drop a counter that
  never fires and cost 4 instructions a pixel (`docs/done/T7.6-rasterizer-optim.md`,
  f4af9e9). A forked copy no longer follows upstream: keep it identical
  except for the change, name the upstream commit it came from in its
  header, and diff it against upstream at every submodule bump.

**When upstream takes the platform layer.** TIC-80's Tanmatsu system layer
went into TIC-80 itself (nesbox/TIC-80 #3211, merged as 8c19b30), with CI
in the annejan/TIC-80 fork's `ci-tanmatsu` branch. That fit TIC-80: a
maintained project with a folder for each system under `src/system/`,
whose maintainer merged the layer. Most 1990s source ports are not like
that, so keep the submodule and the outside changes above as the default.
Offer a platform layer upstream only when the project is active and its
maintainer agrees to take it. This is the one allowed exception to
`SKILL.md` rule 4. tanmatsu-lara's in-place edits (section "Layout") are a
warning, not an exception.

Two other projects carry deep changes differently, and say so: tab5-pc
keeps a pinned commit plus a numbered patch queue that a fetch script
applies in order and stops on the first failure (yejun/tab5-pc
`tools/fetch_vendor.sh`); retro-go-tab5 vendors upstream whole and keeps a
script-made list of which of its 841 upstream files are identical (746),
changed (70) or dropped (25) (andjiang0083/retro-go-tab5 `README.md:268-278`).
For a frozen 1990s source release, the outside changes above stay simpler.

Smaller tools, all in use: a `-D` rename (`-Dapp_main=sw_app_main`, because the game's entry has the name of ESP-IDF's); leaving a file out and supplying its symbols from `port/`; reading the source lists out of upstream's own CMake files, so that an update needs no change (tanmatsu-shockolate: `ss_read_list()`; tanmatsu-redalert: `vc_read_list()`).

## Toolchain traps on riscv32-esp-elf

Set engine options per source file with `set_source_files_properties(... COMPILE_OPTIONS ...)`. Port files keep ESP-IDF's own options. A port file that includes engine headers is built like the engine (`port_engine_srcs` in Duke3D and Shadow Warrior).

| Trap | Symptom, or the reason in the build file | Fix | Where |
|---|---|---|---|
| `int32_t` is `long`, not `int`. Old code declares with one and defines with the other. | `error: conflicting types for 'AfileGetAudio'` (System Shock, first compile) | In the prefix header: `#undef` and `#define` `__INT32_TYPE__` as `int`, `__UINT32_TYPE__` as `unsigned int`, and the same for `__INT_LEAST32_TYPE__` and `__UINT_LEAST32_TYPE__`. Both types are 32 bits and C linkage does not see the difference. | tanmatsu-duke3d: port/duke_prefix.h; tanmatsu-descent: port/dxx_prefix.h. System Shock passes `-U__INT32_TYPE__ -D__INT32_TYPE__=int` on the command line. Shadow Warrior compiles without it. |
| The same, in one file only | `uint32_t*` is `unsigned long*` and does not convert to `unsigned int*` | `-fpermissive` for that file | tanmatsu-redalert: components/vanillaconquer/CMakeLists.txt, `pk.cpp` |
| The FPU is single precision. `double` runs in software. | Duke3D's mixer and reverb work in `double` for every sample. A port for another microcontroller (pico-duke3D) measured the double mixer at 65% of the output rate, so Duke3D used float from the start. On the P4, raoulh/esp_duke measured it later: 11 ms for an 11.6 ms page at 12 or more voices, the frame rate from 20 to 2.4 fps (`audio.md`). | For those sources only: a second prefix header that includes the libc headers first and then does `#define double float`, plus `-fsingle-precision-constant` | tanmatsu-duke3d: port/duke_audio_prefix.h |
| `-Ddouble=float` on the command line | `error: both 'long' and 'float' in declaration specifiers` (libc has `long double`) | The header above, not `-D` | same |
| `sizeof(double)` written as the number 8 | Sounds on the right came out of the left speaker | Patch `+= 8` to `+= sizeof(double)`; grep the retyped sources for such numbers | tanmatsu-duke3d: CMakeLists.txt, patch of `multivoc.c` (fcb608c) |
| `double` as `float` where the engine checks its own tables | Shadow Warrior's engine builds its sine table in double precision and checks the checksum | Do not use the trick there | tanmatsu-shadowwarrior: CMakeLists.txt, comment above `engine_opts` |
| `char` is unsigned on RISC-V | The code was only ever run where `char` is signed (reason; no symptom recorded) | Use the `char` signedness that upstream's own build uses: `-fsigned-char` for x86-only code. Descent keeps upstream's `-funsigned-char`. | `-fsigned-char`: Red Alert, System Shock, Duke3D, Shadow Warrior. `-funsigned-char`: tanmatsu-descent: components/dxx/CMakeLists.txt |
| GCC 14 and later make implicit declarations and int/pointer mixes errors in C | Compile errors in code that desktop compilers still accept | `-fpermissive` for C sources only | tanmatsu-duke3d, tanmatsu-shockolate |
| C23 no longer takes the code's own `true` and `false` or its old-style declarations | Reason in the build file | `-std=gnu17` | tanmatsu-duke3d, tanmatsu-shadowwarrior |
| Variables are defined in headers | Reason in the build file | `-fcommon` | same |
| The engine reads a float as an int and counts on pointer arithmetic that wraps past buffer ends | Reason in the build file | `-fno-strict-aliasing -fwrapv-pointer -fno-aggressive-loop-optimizations` | same |
| A `-D` rename of a libc function | `'fgetc' has not been declared in '::'` in `<cstdio>` | Limit it to C: `$<$<COMPILE_LANGUAGE:C>:...>` | tanmatsu-shockolate: components/shockolate/CMakeLists.txt (4997e4c) |
| The engine throws and catches C++ exceptions | ESP-IDF builds without them by default | `CONFIG_COMPILER_CXX_EXCEPTIONS=y` | tanmatsu-descent: sdkconfigs/tanmatsu |
| The toolchain's libstdc++ has no atomic lock policy, so every `shared_ptr` makes a mutex | Internal RAM runs out with thousands of `shared_ptr`s, then a crash in a destructor (`symptoms/3-crash-at-load.md`) | `$<$<COMPILE_LANGUAGE:CXX>:-D_GLIBCXX_HAVE_ATOMIC_LOCK_POLICY>` for the component | tanmatsu-xcom NOTES.md, builds 1 and 2 |
| `long double` is 128-bit soft float on riscv32 (80 bits on x86) | x86emu, under BRender's asm-to-C rasterisers, keeps the x87 stack in `long double`: an `__addtf3` or `__multf3` call for every stack operation of every triangle set-up | A patched copy of the header with `double` (the code sets 53-bit precision, so the results stay the same). Check: `riscv32-esp-elf-nm application.elf \| grep tf3` shows nothing | tanmatsu-dethrace: components/dethrace/CMakeLists.txt, the `x86emu.h` patch (4b1236d); `docs/engine-speed.md`, technique 1 |
| x87 code converts to fixed point with a magic number: add 1.5 x 2^E, store as double, read the low word. In `float` the sum loses those bits | The x87 stack moved to `float` for speed | Keep the trick exact: mark the slot with the magic number instead of adding it, and build the stored bits from the float at the store. Any other operation on a marked slot does the real add and counts a "slow add"; on the host a race must count 0 | tanmatsu-dethrace: components/dethrace/port/dr_x87.h (4b1236d). On the badge: set-up 21% to 15% of a race |

Warnings: `-w` for upstream sources only. Upstream code is not the port's to fix, and the port's own files keep their warnings.

Optimisation: `-O2` for the component, and `CONFIG_COMPILER_OPTIMIZATION_PERF=y` for ESP-IDF. Close to the 50-page limit, use `-O2` only for the files a profile names: on OpenXcom's Engine, Globe and Map files it cost 203 KB over `-Os`, and the debug build fit its 3200K `ota_0` only at `-Os` everywhere (tanmatsu-xcom build logs 1 and 2). Its release build takes `-O2` for 32 hot files (the yaml-cpp parser, battlescape AI, line of sight, pathfinding and sprites, the surface code), about 107 KB, leaving 4% of the slot: rulesets load in 18 s instead of 22, and the playtester called it "extremely playable" (on the badge). Pick the files by measuring each one's `-O2` size cost with the release compile commands (tanmatsu-xcom `components/openxcom/CMakeLists.txt:148-150`, `fast_srcs`, eef2a8d; NOTES.md, release build R1, 6ca9ded). `-Os` for the whole engine made System Shock 92 KB smaller (1,630,960 to 1,538,768 bytes) and was reverted for speed. `-Os` on files that never run in play is the size tool that held (see "Partition table and size"). Keep an upstream per-file exception: Duke3D builds `premap.c` with `-O0`, as upstream's build does. What it is worth, from others: esp_duke moved its engine from ESP-IDF's default `-Og` to `-O2` and went from 28.5 to 35.5 fps, 65 KB smaller (raoulh/esp_duke `docs/done/T7.4-reglages-compilo.md:23-33`, 9666751). It measured `-O3` on two files at 6% more and held it back until it could check the output, then took it once a per-frame CRC of the framebuffer was the same (raoulh/esp_duke `docs/done/T7.4-reglages-compilo.md`, `docs/done/T7.6-rasterizer-optim.md`; the CRC check is in `diagnostics.md`). At `-Os`, GCC would not inline SynthEngine's `static inline` span functions, 28,000 calls a frame; `-O2` took a flat fill from 22.0 to 19.4 ms. `ceilf` and `floorf` stayed library calls even at `-O2`, 57,000 a frame; inline integer versions took it on to 13.4 ms (nullislandspace/tanmatsu-synthminer-grace `claudeplans/synthminer.md:3730-3744`, F-39). Grep the renderer's hot loops for `floor`, `ceil` and `round`.

More, from others:

- **ESP-IDF builds every file with `-fno-jump-tables -fno-tree-switch-conversion`**
  (top-level `CMakeLists.txt:294-300`), so a big `switch` becomes a chain of
  compares. The Windows 95 port turns jump tables back on for its hot
  interpreter files only (winitboonkliang/windows95-esp32p4
  `esp/main/CMakeLists.txt:51-60`; gain not measured alone). Candidates in a
  game: a script interpreter (Build's CON, SCUMM), a big opcode or state
  `switch`. Not for code that runs with the cache off.
- **`-O` changes floating-point results** where GCC fuses `a*b+c` into one
  `fmadd`. Portals keeps every file its replays run at `-Os` so recordings
  play the same (annejan/tanmatsu-portals-grace `CMakeLists.txt:125-135`).
  An engine with float-based demo playback needs the same care when the
  component goes to `-O2` or `-O3`: compare a recorded demo before and after.
  The same fusing makes a host test blind: GCC's default
  `-ffp-contract=fast` makes `fmadd.s` on the P4, and x86-64 has no fused
  multiply-add without FMA flags, so a bit-exact test on the PC does not
  test the badge's arithmetic. Build every file whose results the host
  checks with `-ffp-contract=off`: 0.7% in tanmatsu-dethrace's rasterisers
  (`components/dethrace/CMakeLists.txt`, the pentprim sources and
  `dr_sqrt.c`, c8ebf07 and 851cad8; `docs/engine-speed.md`, technique 9).
- **Without C++ exceptions, `new (std::nothrow)` aborts instead of returning
  NULL**: libstdc++'s nothrow form calls the throwing one inside a `try`.
  esp-gbx replaces the four nothrow `operator new` overloads with `malloc`
  and `memalign` (zhing2006/esp-gbx `components/platform/src/esp/platform.cpp:181-197`).
  An engine that checks for NULL to degrade gracefully needs that, or
  exceptions on.
- **Where code runs is not tested on the badge.** Flash and PSRAM are separate buses
  on the P4. Espressif's Quake runs from PSRAM (`CONFIG_SPIRAM_XIP_FROM_PSRAM=y`);
  alexkid77's Quake 2 turned it off; neither measured. The BasiliskII
  emulator copied 500-710 KB of generated code to PSRAM for 4.6% more
  (amcchord/M5Tab-Macintosh `EMULATOR_PERFORMANCE.md:322`). Shrinking the L2
  cache does not give a big function room in IRAM: the link still failed
  for a 135 KB function (winitboonkliang/windows95-esp32p4 `README.md:371-375`).

## Engine statics in PSRAM

Move the engine's `.bss` and `COMMON` to PSRAM with a linker fragment. Reason: the engines keep their state in static arrays (about 750 KB in Red Alert, 3 MB in Duke3D, 5 MB in Shadow Warrior) and internal RAM cannot hold that. Without the fragment Red Alert's first link failed: `Total discarded sections size is 694175 bytes`, and the linker crashed.

```
[scheme:duke3d_extram_bss]
entries:
    bss -> extern_ram
    common -> extern_ram

[mapping:duke3d]
archive: libduke3d.a
entries:
    if ESP_ALLOW_BSS_SEG_EXTERNAL_MEMORY = y:
        * (duke3d_extram_bss)
        audio (default)
        display (default)
```

- **Bring your own scheme.** ESP-IDF's `extram_bss` scheme is defined in `components/esp_wifi/linker.lf`. A component mapping that names it only works when Wi-Fi is in the build (tanmatsu-redalert: components/vanillaconquer/linker.lf, 7c39908).
- **Register it**: `LDFRAGMENTS linker.lf` in `idf_component_register`, and `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`.
- **List the port's own files as `(default)`.** The `*` line also takes the port layer in the same archive. Descent's fragment had moved the audio task's output block to PSRAM against the comment in `audio.c`; a reader from another session found it, no symptom was seen (tanmatsu-descent: components/dxx/linker.lf, 468a499). Keep internal: the audio block, the display state, input, log and crash state. Full lists: tanmatsu-duke3d and tanmatsu-shadowwarrior, `linker.lf`.
- **An entry names one source file without its ending**: `audio` is `port/audio.c`, not `port/sw_audio.c`. ldgen matches the entry as `<name>.*.o`, `<name>.o`, `<name>.*.obj` or `<name>.obj` (ESP-IDF v6.0.2 `tools/ldgen/ldgen/entity.py:194-197`), so an object that the build makes itself, such as tanmatsu-dethrace's renamed `c1_work.c.obj`, is listed as `c1_work` (`components/dethrace/linker.lf`, 4a584ac).
- **The published fragments of tanmatsu-redalert and tanmatsu-shockolate have no exceptions.** Do not copy those two.
- **A fragment cannot move data with start values.** Shadow Warrior moves 176,875 bytes (about 173 KiB) of initialised tables with a compiler launcher (tanmatsu-shadowwarrior: components/shadowwarrior/tools/data_image_cc.py). When the feature is not needed, leave the file out and link stubs: DOSBox Pure's DOS keyboard layouts and codepages are 103,246 bytes of tables with start values (`src/dos/dos_keyboard_layout_data.h`, `dos_codepages.h`, both included only by `dos_keyboard_layout.cpp`; libretro/dosbox-pure e39497e), and the badge has one US keyboard, so tanmatsu-dosbox filters out `dos_keyboard_layout.cpp` and its stubs keep the US layout and codepage 437 (tanmatsu-dosbox `components/dosbox/CMakeLists.txt`, `port/dbp_stubs.cpp`; not published).

## sdkconfig audit for day one

Fragments apply in the order `general`, `<device>`, `release`; a later one wins. Put the same change in `tanmatsu` and, if the port still has it, `konsool`.

| Key | Value | File | Reason |
|---|---|---|---|
| `CONFIG_ESP_SYSTEM_PANIC_PRINT_REBOOT` | `y` | device | The template's `general` has `CONFIG_ESP_SYSTEM_PANIC_PRINT_HALT=y`. No serial console can be counted on (see `diagnostics.md`), so a halt is a frozen badge. OpenLara froze on every crash until 80ae15e. |
| `# CONFIG_ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP is not set` | off | general | The default is `y`. LP RAM is not cacheable; an SD card buffer that malloc put there failed its DMA with sdmmc error 0x106 (tanmatsu-lara 4c9d616, tanmatsu-shadowwarrior 0f0d4c6). Descent (198c234), System Shock (096e856) and Red Alert (8c62ae8) added it later. The published `general` of Duke3D does not have the line. |
| `CONFIG_SPIRAM`, `CONFIG_SPIRAM_SPEED_200M` | `y` | device | In the template already. |
| `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY` | `y` | device | Needed by `linker.lf`. |
| `CONFIG_SPIRAM_ALLOW_STACK_EXTERNAL_MEMORY` | `y` | device | The game task of the five submodule ports has a 256 KB stack in PSRAM: `xTaskCreatePinnedToCoreWithCaps(..., MALLOC_CAP_SPIRAM \| MALLOC_CAP_8BIT)`, core 0, priority 5 (tanmatsu-duke3d: port/duke_tanmatsu.c, `GAME_STACK_SIZE`). ESP-IDF v6.0.2 maps the key to `CONFIG_FREERTOS_TASK_CREATE_ALLOW_EXT_MEM`. |
| `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL` | `512` | device | The default is 16384. The engine makes many small long-lived allocations that would use up internal RAM. Red Alert went from 2048 to 512 (08cb968). Shadow Warrior uses 128, because the game allocates 288 bytes for every actor; the comment in its `sdkconfigs/tanmatsu` gives the reasoning and records no measurement. |
| `CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL` | `65536` | device | In the template: 64 KB of internal RAM kept for drivers. |
| `CONFIG_ESP_MAIN_TASK_STACK_SIZE` | `8192` | general | In the template. `main` brings up the board and starts the game task; the game does not run on this stack. |
| `CONFIG_FREERTOS_HZ` | not set: 100 | - | See the trap below. System Shock sets 1000 for the engine's `SDL_Delay(1)` loops and its MIDI sequencer. |
| `CONFIG_COMPILER_OPTIMIZATION_PERF` | `y` | device | `-O2` for ESP-IDF. |
| `CONFIG_COMPILER_OPTIMIZATION_ASSERTIONS_SILENT` | `y` | device | Never `..._ASSERTIONS_DISABLE`: the wifi-manager component does real work inside `assert()` (`sdkconfigs/release`, comment). |
| `CONFIG_CACHE_L2_CACHE_256KB` | `y` | device | Bigger L2 cache for the software renderer. It costs 128 KB of internal RAM (raoulh/esp_duke `sdkconfig.defaults:69-77`); a GBA emulator measured only about 2 points from it, but the same change cut its internal JIT code pool from 192 to 64 KB (zhing2006/esp-gbx `docs/esp32p4-performance.md:64,77`), so a port short of internal RAM should measure. For an SNES emulator Retro_Metro measured 18.90 ms a frame with 128 KB and 64-byte lines, 17.61 with 128-byte lines, and 15.50 with 256 KB and 128-byte lines; the line size is not isolated at 256 KB (adafruit/Adafruit_Retro_Metro `extras/DEVNOTES.md:1295-1307,1352-1359`). winitboonkliang's two Doom ports (doom-esp32p4, doom-esp32p4-hd) take 512 KB with 128-byte lines (`sdkconfig.defaults:11-12`), unmeasured. |
| `CONFIG_ESPTOOLPY_FLASHMODE_QIO` | `y` | device | In the template and all six ports. esp_duke measured DIO against QIO at 640x480: 17.6 to 19.7 fps; at 320x200, 42.4 to 54.0, because hot loops that miss the 16 KB instruction cache fetch from flash (`sdkconfig.defaults:25-47`, 88499f1). The generated sdkconfig keeps `CONFIG_ESPTOOLPY_FLASHMODE="dio"` with QIO on; that string only reflects the ROM boot step (esp_duke `sdkconfig.defaults:35-41`). Check `CONFIG_ESPTOOLPY_FLASHMODE_QIO=y`. esp_duke confirmed it live with the boot line `spi_flash: flash io: qio`. On the badge that line is only on the P4's console, so do not open a `ttyACM` for it. Never run esptool, `make flash` or `idf.py flash` on any `ttyACM` of a connected badge: on the C6 the reset takes the radio and the running badge down; on the P4 console `idf.py flash` writes over the bootloader and the launcher in ota_0, and badgelink goes with them (`diagnostics.md`). |
| `CONFIG_LCD_DSI_ISR_IRAM_SAFE` | `y` | device | In all six. ESP-IDF v6.0.2 renames it `CONFIG_LCD_DSI_ISR_CACHE_SAFE`. It keeps the panel refreshing while flash is written, and makes the driver refuse display callbacks outside IRAM (`display.md`). |
| `CONFIG_FREERTOS_USE_TRACE_FACILITY` | `y` | device | Task lists for the debug build's stall report. |
| `CONFIG_SPIRAM_MEMTEST`, `CONFIG_BT_ENABLED`, `CONFIG_ESP_HOSTED_ENABLE_BT_NIMBLE` | `n` | device | The ports turn these off against the template. The files give no reason. |

**After any change to `sdkconfigs/*`, delete the generated `sdkconfig_<device>` and `sdkconfig_<device>-release`.** They are git-ignored and win over the fragments. OpenLara had to edit the LP RAM key in both generated files by hand. `make clean` removes them, and also `managed_components`.

**A timer period is whole 10 ms ticks.** konsoolnes made its NES frame timer with `xTimerCreate(..., configTICK_RATE_HZ / frequency, ...)`: 100 / 60 is 1 tick, so the NTSC games ran at 100 Hz. Forcing PAL made it 2 ticks, an exact 50 Hz (ranzbak/konsoolnes `main/nofrendo/src/esp32/video_audio.c:68-73`, 5b0949e). tanmatsu-c64 and gpsp-esp32 set `CONFIG_FREERTOS_HZ=1000`. That does not fix this timer: 1000 / 60 is 16 ticks, 62.5 Hz. Time frames with `esp_timer` (`symptoms.md`), as tanmatsu-c64 does: a periodic `esp_timer` of 19950 us releases one PAL frame (badgeteam/tanmatsu-c64 `main/main.cpp:197-206,380-390`, 5ef8625). An app that starts its emulator again for each game creates the `esp_timer` once, then `esp_timer_stop()` and `esp_timer_start_periodic()` at each start: a timer made again at each start leaves the old one firing (badgeteam/tanmatsu-nofrendo `main/nofrendo/src/esp32/video_audio.c`, `osd_installtimer()`, 3ba8af2; the leak was not measured).

**An invisible Kconfig symbol cannot be set.** A `config` with no prompt always takes its default, and the build does not warn (badgeteam/tanmatsu-c64 `CLAUDE.md:100-106`, 5ef8625). Check the symbol in `$IDF_PATH/components/*/Kconfig*` before you believe a change took effect.

**The tick is 10 ms.** `pdMS_TO_TICKS(n)` is 0 for n under 10, and `vTaskDelay(0)` does not sleep. Red Alert's USB poll task slept `pdMS_TO_TICKS(8)`, spun on core 1 and starved the USB host tasks: no mouse (12be5f5). A queue wait is the same: tanmatsu-dethrace's input task polled `xQueueReceive(..., pdMS_TO_TICKS(5))` at priority 6 on core 1 and starved the drawing task, a black screen (3e43048; `symptoms/1-black-screen.md`). Use `vTaskDelay(1)` and a wait of 1 tick as the shortest, and grep for `pdMS_TO_TICKS` with a small value before the first run. For a 1 ms `SDL_Delay`, sleep whole ticks and busy-wait the rest (tanmatsu-duke3d: port/sdl12_core.c, `SDL_Delay()`).

**Debug against release.** `make build RELEASE=1` adds `sdkconfigs/release`, defines `<X>_RELEASE`, and uses its own `build/<device>-release` and `sdkconfig_<device>-release`, so both variants exist side by side. The fragment sets `CONFIG_LOG_DEFAULT_LEVEL_NONE=y`, `CONFIG_LOG_MAXIMUM_EQUALS_DEFAULT=y`, `CONFIG_ESP_CONSOLE_NONE=y`, `CONFIG_ESP_SYSTEM_PANIC_SILENT_REBOOT=y` and turns the trace facility off. The code leaves out the SD log, the crash report and the heartbeat under `#ifndef <X>_RELEASE`. Measured: Duke3D 0x14f990 bytes debug, 0x128c70 release; Shadow Warrior 1,804,880 and 1,638,384.

## BSP version

Pin `badgeteam/badge-bsp: "=2.0.3"` and `robotman2412/pax-gfx: "=2.2.2"` in `main/idf_component.yml`, and put `"bsp_version": 2` directly below `revision` in the application entry of `metadata/metadata.json`. Reason: the app repository reads the key as "the major BSP version used to build this application, used to indicate support for newer hardware such as the updated Tanmatsu display". The template pins `=2.0.3` upstream, but an old checkout of it seen here still pinned `=1.1.0`: check the pin after every copy. OpenLara started on BSP 1.6.4 and moved to 2.0.3 in its first hour (tanmatsu-lara e42255d: nine files, its hand-made SD mount removed).

## Partition table and size

`partition_tables/16M.csv` is the same in all seven ports, with the same contents as the template's `partition_tables/esp32p4-16mb.csv`: two app slots of 2048K (`ota_0`, `ota_1`), `appfs` 8192K, `locfd` 3968K. Keep it.

- **The app must stay under 0x200000 bytes.** The app is not flashed to `ota_0`; the launcher starts it from AppFS. But the ESP-IDF build checks the image against the smallest app slot and fails: `Error: All app partitions are too small for binary application.bin size 0x201c70` (Descent, after USB input added about 100 KB).
- **Fix that held: `-Os` on cold files.** Descent set `-Os` on network play, demos, menus, scores, saved games and settings files: 0x1f6200 bytes, 2% free (tanmatsu-descent: components/dxx/CMakeLists.txt, 3162f4d).
- **Second fix: `# CONFIG_ESP_ERR_TO_NAME_LOOKUP is not set`.** It brought Red Alert's debug build to about 2.09 MB, 5.6 KB under the limit (tanmatsu-redalert: sdkconfigs/tanmatsu, 60c5825).
- **Find the size with `make size-components` and `make size-files`** (the sessions ran `python -m esp_idf_size --archives build/<device>/application.map`). The tool books all merged strings of the program under one library: it showed 134 KB (Descent) and 163 KB (Red Alert) of read-only data in `libesp_stdio`. That number is not a lead; both sessions chased it first.
- **Look for data compiled in as source.** An `#include`d image or font is `.rodata`. Commander Genius includes its fonts as XPM at 1x, 2x, 4x and 8x (`GsKit/graphics/GsFontLegacy.cpp:12-15`): a trial link was 2,712,747 bytes, and 1,751,251 without the 4x and 8x files; `GsFont8x.xpm` alone is 1.05 MB. They serve only game scales 4 and 8; tanmatsu-keen leaves them out (`components/commandergenius/CMakeLists.txt:128-146`, 9364174; NOTES.md, "Decisions").
- **The real limit is 50 AppFS pages: 3,276,800 bytes.** The 2048K slot only feeds the build's size check. At start, the launcher's AppFS bootloader maps no more than the first 50 64K pages of an app (`tanmatsu-launcher/managed_components/badgeteam__appfs/src/appfs.c:488`, `appfsBlMmap()`, the loop `i < 50`), and it reads the whole image through that mapping to load it. A 2,111,328-byte ScummVM (33 pages) started. A 3,427,472-byte one (53 pages) gave a black screen before the app's chooser: its log on the SD card was not touched, so `app_main` never ran. A 3,183,776-byte build (49 pages) started (tanmatsu-scummvm, 2026-12-07).
- **To go over 2048K, make the one app slot in the port's own table 3200K.** The table only feeds the build's size check: the badge keeps the launcher's table. The build then refuses an app that would not start. ScummVM's table has one slot, `ota_0` 3200K, with the reason in a comment (tanmatsu-scummvm: partition_tables/16M.csv).
- **Still too big: load the engines as plugins.** ScummVM's first version took 49 of the 50 pages with two engines. Version 0.2.0 builds each engine as a file `<engine>.plg`, linked to run at a fixed 4 MB area in PSRAM against the app's own symbols (`--just-symbols`). Loading one is a copy, a cache sync and its constructors: no relocation, no symbol table. The app with the core and every engine's detection is 2058 KB, 33 pages. Each plugin holds the SHA-256 of the app's ELF file, so a plugin from another build is refused (tanmatsu-scummvm 29b6eb8). The plugins ship as app repository assets.
- **AppFS is the second limit, and all installed apps share it.** Its size is in the base `tanmatsu` skill. Four of the ports together took 6428K of it, so the six do not fit on one badge. The ports now install on the SD card, and the launcher copies them into AppFS at start (section "Makefile targets"). What else to do when it is full is in `references/shared-badge.md`.

## Makefile targets

The `Makefile` is the same file in the five submodule ports but for slug, title, the release macro and the SD targets: tanmatsu-shadowwarrior has no `install-sd`. tanmatsu-supaplex, the seventh port, has `install-data` and `install-bundle` for its freeware data in its place (be569d4). `DEVICE` is `tanmatsu` (default) or `konsool`.

| Target | What it does |
|---|---|
| `make build [RELEASE=1]` | `idf.py build` into `build/<device>[-release]` |
| `make buildall` | `build` for `tanmatsu`, then `konsool` |
| `make reconfigure` | Runs the CMake configure step again with the same parameters |
| `make size`, `size-components`, `size-files` | `idf.py size...` |
| `make clean` | Removes the build folder, `managed_components` and every `sdkconfig_*` |
| `make badgelink` | Clones the badgelink tool and makes its Python environment |
| `make install [RELEASE=1]` | `build`, then `install-metadata`, then the AppFS upload of `$(BUILD)/application.bin`. With `RELEASE=1` it installs the release build. |
| `make install-sd [BIN=<file>]` | `build`, then uploads `metadata.json`, the icons and the binary, named as `executable` in `metadata.json`, to `/sd/apps/<slug>/`. Nothing goes into AppFS. `BIN=` names another binary, such as a release download (tanmatsu-descent 3045db2) |
| `make uninstall-appfs` | Deletes the AppFS copy and `/int/apps/<slug>/` of `make install` (tanmatsu-descent 3045db2) |
| `make run` | Starts the app by slug |
| `make prepare` | Installs ESP-IDF v6.0.2 into `./esp-idf`. A `.IDF_PATH` file with the path of an existing install avoids it. |

**Install on the SD card when AppFS is full.** The launcher lists an app from
`/sd/apps/<slug>/` and, when it starts, copies the binary into AppFS ("Copying
app to AppFS...", a few seconds). With "Auto-cleanup AppFS" on, it makes room
by evicting the least recently used apps, but only apps whose binary is also
in `/int/apps` or `/sd/apps`. An app uploaded only with `appfs upload` is never
evicted, because the launcher cannot restore it (tanmatsu-launcher:
`main/app_management.c`, `app_mgmt_cache_to_appfs()`,
`app_mgmt_appfs_evict_lru()`, `app_mgmt_can_uncache()`). Shadow Warrior
tested this first by hand; Descent (3045db2), System Shock (0cc1115),
OpenLara (96beb17), Duke3D (7b08a40) and Red Alert (a798b19) have the target.
When the app is already in AppFS, the launcher starts that copy. It copies
the SD binary again only when its size or revision differs and the setting
"On AppFS mismatch auto-reinstall" is on; otherwise the list shows
`[Mismatch]` (tanmatsu-launcher: `main/menu/apps.c`). So after `make install`,
or before a retest of a new SD build, delete the AppFS copy with
`make uninstall-appfs`.

- **`fs mkdir` on a folder that exists makes badgelink wait for a time-out.** The folder is not harmed. The targets run `fs stat` first and `fs mkdir` only when it fails (tanmatsu-descent: `Makefile`, comment above `install-sd`).
- **Keep settings and saved games out of `/sd/apps/<slug>/`.** The launcher deletes that folder when it installs a new version from the app repository (`storage-memory.md`).

The copied `Makefile` still has `flash`, `flashmonitor`, `erase` and `monitor` with `PORT ?= /dev/ttyACM0`. Never run `flash`, `flashmonitor` or `erase`: they write the chip over serial, and the base `tanmatsu` skill says why that is forbidden. Do not run the template's `monitor` target either: it resets the chip and guesses `PORT`. Reading the console is fine with `idf.py -p <tty> monitor --no-reset` on the P4's tty (`diagnostics.md`, the paragraphs before "Put these in the first build"). Delete the four targets in a new port. tanmatsu-supaplex did, with a comment that says why (`Makefile`, 0e458a6).
