# Scaffold: partition table, size and Makefile targets

Part of `../scaffold.md`, which has the start of this reference and the list of its
other parts. Other file names here are in `references/`, one folder up.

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

- **An engine that throws only to quit and for fatal errors builds without C++ exceptions, from outside.** fheroes2: a force-included header with `#define throw ::Thrower() =`, `#define try if (true)` and `#define catch(X) if (false)`, after `#include <bits/stdc++.h>` so that the library's own headers are read before the three words change meaning. The few places that catch what the C++ library throws (`std::stoi`) and the one bare `throw;` are changed in copies of their files. Exception tables and unwind code were 630 KB of the engine; the first link was 569 KB over the 3,276,800 limit, and with the header 2,804,496 bytes (annejan/tanmatsu-homm2 `components/fheroes2/port/fh_noexcept.h`, e5683aa; links, not run on the badge).
- **Take the radio out of `main/CMakeLists.txt` when the game has no network.** With `esp-hosted-tanmatsu`, `tanmatsu-wifi` and `bt` no longer required, OpenJazz's app went from 1,939,184 to 1,561,120 bytes, 378 KB less (openjazzfortanmatsu 5d8d5ba, not published; build only). What linking them starts at boot is in `storage-memory.md`, "The radio shares the SD/MMC controller".
- **Turn the run-time flags of games you do not ship into `(0)`.** Rednukem shares its code with other games through macros such as `REALITY` and `DEER`; defined as `(0)`, the linker drops their code and static data (annejan/tanmatsu-rr 1e1ad88: `components/rednukem/patches.cmake`; build only).

## From ESP-IDF v6.0.2 to v6.1.1

The compiler is the same (esp-15.2.0_20251204 in both `tools/tools.json`), and three apps on badge-bsp 2.0.3 needed no
change of their code. Alone in the Dark passed its scripts on the badge with it on 2026-12-31, and CEH runs on it
(annejan/tanmatsu-aitd ac2de49, NOTES.md; annejan/tanmatsu-ceh).

- **Set** `IDF_VERSION ?= v6.1.1` in the `Makefile` and the container `mirror.gcr.io/espressif/idf:v6.1.1` in the CI, and
  delete the generated `sdkconfig_*` and the build folder. With an ESP-IDF that you installed by hand, `.IDF_TOOLS_PATH`
  names the folder that has `python_env/idf6.1_*`: `~/.espressif`, not the default `~/.espressif/tools`.
- **Look at the size.** An app grows by 16 to 26 KB, most of it in ESP-IDF's own parts for files, DMA and the card. In
  Alone in the Dark the memory for DMA and the largest stack frame stayed the same; Aliens versus Predator lost 1.6 KB of
  internal RAM (NOTES.md, not published).
- **The least free internal RAM reads 64 KB too low.** `heap_caps_add_region_with_caps()` now gives a heap that is added
  after the start a lowest value of 0 (`components/heap/heap_caps_init.c:326`), and the pool of
  `CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL` (65536) is added then. So `heap_caps_get_minimum_free_size()` showed 168 KB where
  the same source on v6.0.2 showed 251 (Aliens versus Predator, both by one script on the badge, 2026-12-31; two builds before v0.1.0, records not published).
  Call `heap_caps_monitor_local_minimum_free_size_start()` once at the start of the app. The port kit does it from v0.4.2:
  its example went from least 218 to least 283 KB, with 292 free (on the badge, 2026-12-31). In a log without that call,
  take the 64 KB off "free" as well before you compare.
- **About 11 KB of internal RAM is really gone** in the same comparison, and what takes it is not known. Total Annihilation
  had 12.8 KB less free when the game starts. 2.4 KB of that is its own code and data; the other 10.4 KB went to ESP-IDF, the
  board's drivers or the port kit, all newer in that build. FATFS was not it there: its buffers were in PSRAM before and after
  (annejan/tanmatsu-bytetactics v0.1.5, NOTES.md, "Internal RAM, step by step"; on the badge). Log the free and the least free
  internal RAM at the start, in the menu and in play, and compare runs with music only with runs with music.
- **Set `CONFIG_FATFS_ALLOC_PREFER_EXTRAM=y` with the move, or FATFS takes internal RAM for each open file.** With `=n`, as in the
  template and nearly every port, `ff_memalloc()` was a plain `malloc()`. Now it asks for DMA memory first, which is internal
  (`components/fatfs/port/freertos/ffsystem.c`, `CONFIG_FATFS_ALLOC_PREFER_ALIGNED_WORK_BUFFERS`, on by default). A game whose `malloc()` gave
  PSRAM (`CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=0`) loses 1,544 bytes for each file open for reading, with a fast-seek table of 256 entries.
  Elite Force keeps ten files open. One script on the badge, one run each, least free internal RAM and the card's part of all loading: v6.0.2
  80,971 bytes and 8.8 s; v6.1.1 48,775 and 8.9 s; v6.1.1 with `=y` 73,411 and 8.9 s (annejan/tanmatsu-eliteforce v0.1.1, NOTES.md for the
  first two; the third was an experiment, 2027-01-01). So the setting costs no speed there. Leave the option for aligned buffers on: to
  switch it off does not help, the last line is then `heap_caps_calloc(…, MALLOC_CAP_DEFAULT)`, which looks in internal RAM first. Before a
  move, count the open files on the PC (`/proc/<pid>/fd`).
- **`mkdir("/sd")` now fails with EINVAL, not EEXIST.** FatFs R0.16 gives `FR_INVALID_NAME` for the root of a card where R0.15 gave
  `FR_EXIST` (`f_mkdir()` in `components/fatfs/src/ff.c`). Code that makes each folder of a path and accepts only EEXIST stops at its
  first part: Elite Force ended at its start with `FS_CreatePath: failed to create path "/sd"`, and every engine of the Quake family has
  that function. After a failed `mkdir()` ask `stat()`: a path that is a folder is good. `std::filesystem::create_directories()` asks
  first and is not touched. A PC build shows the fault only when its `mkdir()` answers as the card does (`-Wl,--wrap=mkdir`)
  (annejan/tanmatsu-eliteforce d23adc1, `components/engine/port/ef_mkdir.c`, `host/card.c`; on the badge).
- **The interrupt watchdog waits 800 ms in place of 300** in an app with PSRAM, so a hang with interrupts off is reported
  later (`ESP_INT_WDT_TIMEOUT_MS` in `components/esp_system/Kconfig`; without PSRAM it is still 300).
- **The panel's `on_refresh_done` is now an old name for `on_frame_buf_complete`**, in the same place of the structure and
  called at the same moment. It works, with a warning (`esp_lcd_mipi_dsi.h`).
- **A copy of an ESP-IDF component in the project must come from the same ESP-IDF.** The PPA driver with 8-bit input
  (`components/esp_driver_ppa`) replaces ESP-IDF's by name, and its sources differ between the two versions. Copy the driver
  of v6.1.1 and make the change there again: v6.1.1 has no 8-bit input of its own. A repair for a job that stays in the
  queue when it comes in while the interrupt ends the last one is no longer needed: v6.1.1 has a `busy` flag under the
  engine's lock (`ppa_core.c`; annejan/tanmatsu-bytetactics 944363d: two runs of three minutes on the badge without a stuck
  job, but the old fault was not provoked there).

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
| `make prepare` | Installs the ESP-IDF of `IDF_VERSION` (v6.0.2 in these ports, v6.1.1 for a new one) into `./esp-idf`. A `.IDF_PATH` file with the path of an existing install avoids it. |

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
`make uninstall-appfs`. With the setting on, the old binary on the card
replaces a newer AppFS install at the next start from the menu
(`playtest.md`, "Unattended runs").

- **`fs mkdir` on a folder that exists makes badgelink wait for a time-out.** The folder is not harmed. The targets run `fs stat` first and `fs mkdir` only when it fails (tanmatsu-descent: `Makefile`, comment above `install-sd`).
- **Keep settings and saved games out of `/sd/apps/<slug>/`.** The launcher deletes that folder when it installs a new version from the app repository (`storage-memory.md`).
- **`fs mv` moves a whole folder on the card**: a cheap way to test another data path without a new upload of hundreds of files (tanmatsu-themehospital NOTES.md; on the badge).
- **A debug build 3 pages smaller, for a full AppFS.** The Amiga port got from 36 to 33 pages with a variant: `CONFIG_LOG_DEFAULT_LEVEL_NONE`, `LOG_MAXIMUM_EQUALS_DEFAULT`, `ESP_CONSOLE_NONE` and no error-name table, `LOG_LOCAL_LEVEL=3` on the port and `main`, and `esp_log_level_set("*", ESP_LOG_INFO)` in `app_main` (annejan/tanmatsu-amiga NOTES.md, 2026-12-16; temporary edits, not committed; on the badge).
- **Or keep your own log lines and drop everyone else's.** Half-Life's `make build SMALL=1` sets `LOG_LOCAL_LEVEL=ESP_LOG_NONE` for every component but its own, in a loop over `BUILD_COMPONENTS`: the debug build went from 29 to 27 pages, the size of the release build, with its own measurements still in. ESP-IDF's errors are silent in it, so it is for measurements, not for finding a fault (annejan/tanmatsu-halflife `CMakeLists.txt`, `sdkconfigs/small`, cbff4ab; build 80, on the badge).

The copied `Makefile` still has `flash`, `flashmonitor`, `erase` and `monitor` with `PORT ?= /dev/ttyACM0`. Never run `flash`, `flashmonitor` or `erase`: they write the chip over serial, and the base `tanmatsu` skill says why that is forbidden. Do not run the template's `monitor` target either: it resets the chip and guesses `PORT`. Reading the console is fine with `idf.py -p <tty> monitor --no-reset` on the P4's tty (`diagnostics.md`, the paragraphs before "Put these in the first build"). Delete the four targets in a new port. tanmatsu-supaplex did, with a comment that says why (`Makefile`, 0e458a6).

`std::format` links libstdc++'s `floating_to_chars.o`, 154 KB, even when no
float is printed. Own definitions of `std::to_chars` for float, double and
long double, made with `snprintf`, keep it out (annejan/tanmatsu-syndicate
`components/freesynd/port/float_to_chars.cpp`, c3fcee3; from
the link map).

A test build with its log on the card need not be large: the error texts of
all of ESP-IDF take 58 KB. `CONFIG_LOG_DEFAULT_LEVEL_NONE`, with
`LOG_LOCAL_LEVEL=3` for the own components and
`esp_log_level_set("*", ESP_LOG_INFO)` at the start, keeps the own log in a
build only 17 KB larger than the release (annejan/tanmatsu-night-shift `sdkconfigs/test`,
`main/CMakeLists.txt`, 9fddeb2; on the badge).
In such a build the port kit's components are silent too:
`CONFIG_LOG_MAXIMUM_LEVEL=0` compiles their log calls out where
`LOG_LOCAL_LEVEL` is not set. In Rise of the Triad the heartbeat was started and
not one line of it came. Set `LOG_LOCAL_LEVEL` for the `tpk_*` components that
you want to read as well, or log the memory and sound figures from the port's
own component (annejan/tanmatsu-rott 5d643fa, `tr_health()` in
`port/badge/tr_tanmatsu.c`; on the badge).

## After a cut, look at what stayed

- `nm --size-sort` on the static data: with the other games' flags at
  `(0)`, one call without a flag (`RT_FreeSoundSlotId`) still kept 0.6 MB
  of Duke Nukem 64 tables (annejan/tanmatsu-rr 3c36a86: `patches.cmake`; build only).
- The hot area's reserve is part of the app: 288 KB for 155 KB of functions
  was two AppFS pages for nothing. Set it from the linked size after each
  change of the list (same port: `RN_HOT_KB`; build only).
- TinyGL's triangle rasteriser is 1.86 MB of RV32 code at `-O2`: every
  option is a template argument. In the app it made a 4.47 MB binary, over
  the 3200K limit; in a PSRAM plugin the app is 2.25 MB and the plugin
  3.24 MB (annejan/tanmatsu-grim 02f91b1:
  `components/scummvm/CMakeLists.txt`; build only).
- CMake keeps the default of an `option()` or a `set(... CACHE)` from the
  first configure. A changed default, such as a new list of engines, is
  ignored in an old build folder without a message: give the value on the
  command line (tanmatsu-scummvm beadc4c).
- **Ask what the app holds for one plugin only.** Follow the symbols of the
  app's library from the app's entry point, and then from each plugin's
  undefined symbols; take the sizes from the map. In ScummVM it was about
  215 KB, 3 AppFS pages. One film decoder (Indeo 3, mostly tables) was 82 KB:
  compile such a file in the plugin that needs it, and the app no longer
  links it (tanmatsu-scummvm 280d094,
  `components/scummvm/CMakeLists.txt`, `indeo3_plugins`; the 215 KB from the
  port's notes, not published; build only).
