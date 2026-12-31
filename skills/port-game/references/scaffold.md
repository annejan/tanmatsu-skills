# Scaffold: repository, build and configuration

How to stand up the project for one port: which sibling to copy, the layout,
how to change an unmodified engine from outside, the riscv32-esp-elf traps,
engine statics in PSRAM, the sdkconfig keys to check on day one, the BSP
version, the partition and size limits, and the Makefile targets. Read it
before `git init`, and again at the first compile error, the first link error
and the first size error. USB ids, flashing rules, the display, audio and input
APIs and the metadata schema are in the base `tanmatsu` skill and are not
repeated here.

**Build a new port with ESP-IDF v6.1.1** (`IDF_VERSION` in the `Makefile`, and the
same version in the CI container). A port in work moves to it now, a released
one with its next update (the human, 2026-12-31). The first ports were built
with v6.0.2, so what this skill read in v6.0.2's sources names that version.
What the move changes is in `scaffold/size-and-make.md`, "From ESP-IDF v6.0.2 to v6.1.1".

## The rest of this reference

Read this file before `git init`. Open a part when its moment comes: `sdkconfig.md` on day one, `patching.md` before the first change to the engine, `toolchain.md` at the first compile or link error, `size-and-make.md` at the first size error and before the first install.

| File | What is in it |
|---|---|
| `scaffold/patching.md` | The engine stays unmodified: ways to change it from outside |
| `scaffold/toolchain.md` | Toolchain traps on riscv32-esp-elf; Engine statics in PSRAM |
| `scaffold/sdkconfig.md` | sdkconfig audit for day one |
| `scaffold/size-and-make.md` | Partition table and size; Makefile targets |

## First build, in order

1. **Pick the sibling and check what is published.** Use the table in the next section. When the sibling is a local checkout, run `git status --short` and `git log @{u}..HEAD --oneline` in it and say in your notes what you copied that is not pushed. A fresh clone does not have those changes.
2. **Copy the scaffold in one command.** The file list is in the next section. Duke3D and Shadow Warrior each copied the scaffold in one command, which took 1 to 3 minutes. Then replace the shared pieces from the section "Best copy of each shared piece".
3. **`git init`, then add the engine as a pinned submodule** at `components/<engine>/<upstream>/`. For a submodule that a sibling already has, `git submodule add --reference <sibling>/.git/modules/<path> <url> <path>` needs no download. The reference must be a folder that stays: a sibling port, never a scratch folder. The submodule keeps a link to it (`objects/info/alternates`), and when a scratch folder was cleaned, tanmatsu-homm2's fheroes2 submodule had `fatal: bad object HEAD`. After the add, run `git -C <path> repack -a -d` and delete that `alternates` file (seen in that checkout, 2026-12-24; repaired there by deleting the file and `git fetch --refetch --tags origin`). `--reference` fails when the sibling's clone is shallow. Then clone with `--depth 1 -b <tag>` into the path, `git submodule add <url> <path>` on that folder, `git submodule absorbgitdirs`, and write `shallow = true` in `.gitmodules` (annejan/tanmatsu-ultima7 f0b20f3).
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
6. **Write `components/<engine>/CMakeLists.txt`.** Source list from upstream's own build files, engine options per source file, the prefix header, `LDFRAGMENTS linker.lf`, the `--wrap` list. For a C++ engine also `WHOLE_ARCHIVE`, with a check after the link and a PC build that links from an archive: without it, files that only register themselves are missing on the badge alone (`scaffold/toolchain.md`, "Linking traps").
7. **Write `linker.lf`** with the new archive name and the exceptions (section "Engine statics in PSRAM").
8. **Raise the BSP's keyboard task where the port starts its input.** All badge keys and the power button come through one task of the BSP with priority 0. Copy the lines from `input.md`, "A game that fills both cores gets no keys", with the log line that says whether the task was found. The lesson stood in this skill, and Jazz Jackrabbit 2 missed it: seven clean scripted runs, and then the owner sat before a menu where no key worked (annejan/tanmatsu-jazz2 f7fdcd0, NOTES.md, "The badge, slot 6: keys"; on the badge).
9. **Build the debug variant with a filter**, so that a build costs a few lines of context: `make build DEVICE=tanmatsu 2>&1 | grep -E "error:|undefined reference|FAILED:|region .* overflowed|binary size"`. Expect compile errors first (see the toolchain table), then undefined references (that list is the platform layer still to write), then the size line.
   For the first build of a new engine, let ninja go on past errors and list
   each one once: `ninja -C build/tanmatsu -k 0 2>&1 | grep 'error:' | sort -u`.
   tanmatsu-devilutionx's first link took two rounds this way.
   A build that went to the background still runs after a hand-back: look with
   `ps -C ninja` before you start another in the same folder. Two ran in one
   for 5 minutes (tanmatsu-rct session, 2026-12-27).
10. **Build the release variant too**: `make build DEVICE=tanmatsu RELEASE=1`. Both must link before anything goes to the badge.
11. **Read the size line.** `application.bin binary size 0x... bytes. Smallest app partition is 0x200000 bytes.` Write down the bytes free.
12. **Check the placement in `build/tanmatsu/application.map`.** `.ext_ram.bss` must have the engine's megabytes. The audio block must be at an internal address. In a Duke3D debug build: `.ext_ram.bss` at 0x48000000, about 3 MB (0x2f87d8); the 2 KB `block` of `audio.c` at an internal address 0x4ff2xxxx, not 0x48xxxxxx. The exact address changes from build to build.
13. **Check `"bsp_version": 2`** in `metadata/metadata.json` against the `badge-bsp` pin.
14. **Stop here.** Installing needs the badge: follow `references/shared-badge.md` of this skill and the base `tanmatsu` skill.

## Start from the newest sibling, not from the template

Copy the scaffold from the newest sibling. Then swap in the best copy of each shared piece from the table in the next section. Do not fill in the template. The newest sibling does not have the best copy of every piece: tanmatsu-shadowwarrior has neither the best crash path nor the best `badge_hid`. Reason for copying: a sibling already has the release variant, the PSRAM linker fragment, the SD log, the crash path, the USB input and the sdkconfig changes. Duke3D (copied from Descent) and Shadow Warrior (copied from Duke3D) were the first ports that played on their first boot, because the copy carried what the earlier ports had learned on the badge. Supaplex, a seventh port by the same process, took its scaffold from Shadow Warrior and the pieces from the table in the next section. By the Supaplex session's own clock it started on the badge 36 minutes after the first prompt about it (session log, `choosing.md`). The four earlier ports each needed 8 to 18 minutes of crash work between the first start with data and the first play. Copying also saves the writing: OpenLara's lead wrote its display, audio and engine glue in about 5 minutes, and Red Alert's lead wrote its port layer in about 7 minutes and needed 7 more for build fixes. Duke3D copied its whole port layer in 1 to 3 minutes. Shadow Warrior copied the display, audio task, SD log, crash log and USB mouse code as fast, and wrote its engine layer new (delegation.md).

| Engine | Scaffold from | Platform layer from |
|---|---|---|
| C engine with its own platform files (Build engine, id Software engines): replace those files | tanmatsu-shadowwarrior | tanmatsu-shadowwarrior: `components/shadowwarrior/port/` |
| SDL 1.2, C | tanmatsu-shadowwarrior | tanmatsu-duke3d: `components/duke3d/shim/` (SDL 1.2 headers) and `port/sdl12_*.c` |
| SDL 1.2, C++ | tanmatsu-shadowwarrior | tanmatsu-descent: `components/dxx/shim/`, `port/sdl12_*.c`, `port/dxx_prefix.h` |
| SDL2 | tanmatsu-shadowwarrior | tanmatsu-shockolate: `components/shockolate/shim/SDL.h`, `port/sdl_*.c` |
| SDL2, an engine that draws with SDL's own surfaces and blitters | tanmatsu-shadowwarrior | tanmatsu-keen, then annejan/tanmatsu-sc2: SDL's surfaces and blitters from an unchanged SDL submodule (2.32.10), every other SDL 2 call in `port/sdl2_*.c`. The split carried over to a second engine, which played on its first boot (`components/uqm/CMakeLists.txt`; on the badge). An engine that blits from two threads needs the lock of `symptoms/3-crash-at-load.md` |
| SDL 3, C, an engine that draws in software | tanmatsu-shadowwarrior | annejan/tanmatsu-rott (5d643fa): `components/rott/shim/SDL3/` (one header of 202 lines with 19 functions, and five small ones that lead to it), answered in `port/tr_input.c`, `tr_video.c` and `tr_run.c`. The engine's own sound and music files are left out, and `port/tr_mixer.c` and `tr_music.c` have their functions, so the stand-in has no audio (on the badge) |
| C++ engine with OpenAL sound | tanmatsu-shadowwarrior | tanmatsu-redalert: `components/vanillaconquer/shim/`, `port/minial.cpp` |

For an engine with its own platform files, take the list of those files from upstream's own build files, leave them out of the source list, and write one file in `port/` for each, with the same functions. Shadow Warrior leaves out jfbuild's `sdlayer2.c` and `startwin_stub.c`, and `port/sw_layer.c` and `port/sw_input.c` take their place (tanmatsu-shadowwarrior: components/shadowwarrior/CMakeLists.txt, header comment). OpenSupaplex is the same case: `port/sp_*.c` and `.h` (about 1,700 lines) take the place of its `sdl2/` and `sdl_common/` files, with the same functions, and the engine stays unchanged (tanmatsu-supaplex: components/opensupaplex/CMakeLists.txt, header comment). For an id Software engine the list is the files of one upstream platform, such as Doom's `i_*.c` or Quake's `sys_*`, `vid_*`, `snd_*`, `in_*` and `cd_*` files. No port has done an id Software engine yet. An engine that picks its platform from a static array of `extern` bootstraps needs no patch for this: leave its SDL file out and define the symbol it already looks for. dethrace's `harness.c` lists `SDL1_bootstrap`, `SDL2_bootstrap` and `SDL3_bootstrap` (dethrace-labs/dethrace `src/harness/harness.c:24-38`, 74cc647); tanmatsu-dethrace defines `SDL2_bootstrap` in `components/dethrace/port/dr_platform.c` with `sdl2.c` left out (4b1236d).

The scaffold comes from tanmatsu-shadowwarrior in every row because its patch function has the most guards. Its published `sdkconfigs/general` has the LP RAM line (0f0d4c6). Its `Makefile` has no `install-sd` target: take that from tanmatsu-descent (section "Makefile targets").

Files to copy: `Makefile`, `CMakeLists.txt`, `.gitignore`, `esp_idf_project_configuration.json`, `dependencies.lock`, `partition_tables/`, `sdkconfigs/`, `.github/`, `metadata/`, `REUSE.toml`, `LICENSE`, `LICENSES/`, `main/`, `components/badge_hid/`, `components/adlmidi/` (not its submodule folder), and the engine component's `CMakeLists.txt`, `linker.lf` and `port/` as the model. On the same machine also copy the git-ignored `badgelink/` folder and the one-line `.IDF_PATH` file: no clone, no Python set-up. The copies of the shared pieces that come with the scaffold carry bugs that another sibling has fixed: replace them from the next section.

## Best copy of each shared piece

**Or pin the port kit instead of copying.** annejan/tanmatsu-port-kit
(https://github.com/annejan/tanmatsu-port-kit, v0.4.2) holds one copy of
the display path (refresh flip, stride, mailbox), audio output, the ring
that measures the codec's rate, badge_hid with the right button names, the
SD log, the crash record and the profiler, as ESP-IDF components, each
with its licence (all MIT or BSD-2-Clause from 2dd8dd4 on; the crash
record, the profiler and the sound ring were GPL-3.0-or-later before),
and `port-kit.mk` with the badgelink targets and a flash guard.
Add it as a submodule and `EXTRA_COMPONENT_DIRS`; its `examples/minimal`
builds with ESP-IDF v6.1.1 (`IDF_VERSION` in its `Makefile`, v0.4.1; its own tests passed
on the badge on 2026-12-31) and still with v6.0.2. tanmatsu-dethrace was the first port to use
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
(tanmatsu-dethrace `sdkconfigs/tanmatsu`). Tell the skill what else breaks.

A port that pins a kit before 3c4b4d4 can still have these faults. Move the pin, run `make reconfigure`
once, and play the build again; or do what the named place says for an older kit:

| Repaired in | Fault in an older kit | Where |
|---|---|---|
| a015847 | a log line over 255 characters is cut, and the next one is glued on | `diagnostics.md`, "The SD log" |
| 91e977e | `tpk_heartbeat_note()` cuts at 240 characters | `diagnostics.md` |
| 8948448 | a DirectInput pad with 12 buttons has wrong names | `input.md`, "Button numbering" |
| 1bb031f | the profiler reads a task that has ended | `diagnostics.md` |
| 4f01f36 | no repair for picolibc's byte behind a full file buffer; with it, off by default | `storage-memory.md`, "fwrite() fills the buffer" |
| c629704 | the amplifier is on at volume 0 | `tanmatsu` skill, `unattended.md` |

The example's tests `faults` and `stack` ran on the badge (2779480); the pad's rule was tested on the PC only.

The table below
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

## BSP version

Pin `badgeteam/badge-bsp: "=2.0.3"` and `robotman2412/pax-gfx: "=2.2.2"` in `main/idf_component.yml`, and put `"bsp_version": 2` directly below `revision` in the application entry of `metadata/metadata.json`. Reason: the app repository reads the key as "the major BSP version used to build this application, used to indicate support for newer hardware such as the updated Tanmatsu display". The template pins `=2.0.3` upstream, but an old checkout of it seen here still pinned `=1.1.0`: check the pin after every copy. OpenLara started on BSP 1.6.4 and moved to 2.0.3 in its first hour (tanmatsu-lara e42255d: nine files, its hand-made SD mount removed).

After every change to `idf_component.yml` read the diff of `dependencies.lock`: when DOSBox dropped pax-gfx, the component manager solved the whole list again and moved `espressif/usb` from 1.6.1 to 1.7.0 (annejan/tanmatsu-dosbox f242ab0). A new version of the port kit changes its `manifest_hash` in the first build: commit that with the update (tanmatsu-descent3, branch `port-kit-0.3.0`, not published). pax-gfx 2.2.3 is out since 2026-12-28, with changes to text and drawing, and repairs for pgui text boxes, thick lines and range setters (robotman2412/pax-graphics v2.2.3). Our ports pin 2.2.2, and nobody has tried 2.2.3 yet.

## An SDL stand-in in place of SDL

An engine that uses little of SDL ports faster with a hand-written `SDL.h`
and one `.cpp` behind it than with SDL. Count first:
`grep -oh "SDL_[A-Za-z_]*\|Mix_[A-Za-z_]*" Source | sort | uniq -c`.
Under about 150 distinct uses with one window and one streaming texture:
write the stand-in. OpenFodder had about 140; its stand-in needs 6 platform
functions, the same file runs in a headless PC build, and the first badge
build linked without an engine change and ran a mission on its first start
(annejan/tanmatsu-fodder `components/openfodder/shim/SDL.h`, `port/of_sdl.cpp`, 7d00e1f;
on the badge).

What the stand-in must do that is easy to miss:

- Send `SDL_WINDOWEVENT_FOCUS_GAINED` once at the start: a game in
  relative mouse mode may ignore motion until it has seen it (e78b163; PC
  only).
- Add all pointer motion since the last poll into one event and clamp it:
  OpenFodder keeps only the last motion event of a poll round and drops a
  motion of more than 100 pixels (57b7926; PC only).
- Run SDL_mixer's "channel finished" callback on the game's thread (at the
  next `Mix_PlayChannel` or poll), not on the audio task: the engine's
  callback may change a `std::vector` without a lock (`port/of_mixer.cpp`,
  57b7926; on the badge, no crash in 3 runs).
- `Mix_LoadWAV_RW` may be given Creative Voice (VOC) data: Cannon Fodder's
  effects in `CF_ENG.DAT`. A reader for block types 1 and 9, 8 bit PCM, is
  60 lines (same file; on the badge).
- Send `SDL_TEXTINPUT` as well as the key events. Without it all works until
  the player must type a name: Exult takes letters for the hero's name and
  for saved games only from that event. The BSP's keyboard events have the
  character (annejan/tanmatsu-ultima7 f0b20f3, `port/sdl2_events.c`, `push_text()`; PC only).
- An engine can wait for a key without any sleep, as Flashback's mission
  screens do. On a PC with a virtual clock that never ends, and on the badge
  it keeps a core busy. Count the looks at the input since the last sleep,
  and sleep after many of them: 5 ms after 2000 there (annejan/tanmatsu-flashback
  f6a9a15, `processEvents()` in `port/fb_stub.cpp`; PC only).
- Make the engine's command line in one function that the PC build and the
  badge build both call. `getopt_long()` takes a shortened option when only
  one matches: `--data=...`, copied from a sibling, was read as REminiscence's
  `--datapath`, with the wrong folder and no folder for saves. The PC tests
  did not see it, because the PC program made its own options
  (annejan/tanmatsu-flashback 38facb6, `fb_arguments()` in `port/fb_files.c`; PC only).
- A game can choose its own settings at the first start and overwrite the
  command line. Return to Castle Wolfenstein runs `highVidhighCPU.cfg` when
  `com_recommendedSet` is 0. That file sets `r_picmip`, `r_lodbias`, the colour
  depth and the mode, and then `vid_restart` starts the renderer a second time.
  Look in the log for "Found high quality video and CPU".
  `+set com_recommendedSet 1` stops it (annejan/tanmatsu-rtcw v0.1.0, `main/main.c`,
  NOTES.md; the engine's `Com_SetRecommended()` in `qcommon/common.c`; the fault on the
  PC, the setting on the badge).

## A second game of one engine tree

DXX-Rebirth's d2x builds from tanmatsu-descent's component by changing the
source list, `DXX_BUILD_DESCENT=2`, the include folder and
`D2X_REBIRTH_HOME`: all seven configure-time patches of the sibling still
find their text. It is a second app, not a second engine in one app:
`DXX_BUILD_DESCENT` is a compile-time constant and each game is 1.1 MB of
code and 8.9 MB of static data (annejan/tanmatsu-descent2 `components/dxx/CMakeLists.txt`,
`SCOUT.md`, e387649; it links, not on the badge).

The port kit's display with three RGB565 pictures and
`tpk_display_picture_busy()` took the place of tanmatsu-quake's own
`display.c` with no change on the engine side: "0.0 ms waiting for the
panel" in every log line (annejan/tanmatsu-hexen2 `components/hexen2/port/h2_vid.c`
`present()`, 9670860; on the badge).
Up to kit 0.3.0 ask it only for a real picture: `tpk_display_picture_busy(NULL)` is true there while the panel is
idle, so a loop that waits for a buffer whose pointer is still NULL never ends. The first picture of a game on the Atari ST waited
that way until the stall detector came (annejan/tanmatsu-atarist v0.1.0, `plat_picture()` in `frame/badge.c`; on the badge).
From 0.3.1 it is false for NULL (annejan/tanmatsu-port-kit 111a56d).
A C++ port includes the kit's `tpk_menu_port.h` and `badge_hid_host.h` inside `extern "C" { }`: in 0.3.1 they have none of their own.
