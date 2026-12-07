# SD card, files and memory

This file covers how a port reads its game data from the SD card and where it
puts its memory on the ESP32-P4: the mount, read speed, start-up checksums,
file names and folders, the radio, one heap option that breaks SD reads,
internal RAM against PSRAM, stack sizes, and how the data gets on the card.
Read it before the first run with game data. Read it again when a load is
slow, a file does not open, an SD read fails or an allocation fails. The base
`tanmatsu` skill has the rules for `/int`, `locfd` and
`format_if_mount_failed`; they are not repeated here.

Citations are `repository: path, symbol (commit)`. A path that starts with
`port/` is in the engine component, for example `components/duke3d/port/`.
Numbers come from the badge log of the session that ported that game, unless
the text says otherwise. BSP facts are from badge-bsp 2.0.3,
`targets/tanmatsu/badge_bsp_storage.c`. ESP-IDF facts are from v6.0.2.

## Mount the card through the BSP

1. Mount with `bsp_storage_mount(BSP_STORAGE_TYPE_SDCARD, "/sd")` after
   `bsp_device_initialize()`. Try 3 times, 300 ms apart. Copy
   tanmatsu-lara: main/main.cpp, `mount_sd_card()`.
2. Do not bring an SD mount helper of your own. The BSP has claimed the card's
   power regulator (on-chip LDO channel 4), and the LDO driver refuses a
   second claim. OpenLara's first run with data failed on this with "SD card
   not found" before the card was read (tanmatsu-lara e42255d). The BSP mount
   also shares the SD/MMC controller with the radio link in the right way.
3. Count the files the engine keeps open. `bsp_storage_mount()` allows 10.
   System Shock keeps up to 31 resource files open (`MAX_RESFILENUM`). An
   open failed with `vfs_fat: open: no free file descriptors`, and the game
   read through a NULL pointer at its splash screen. Fix:
   `bsp_storage_mount_advanced(BSP_STORAGE_TYPE_SDCARD, "/sd", 40, false)`
   (tanmatsu-shockolate: main/main.c, `SD_MAX_FILES`, 89cff77).
4. Add your own files to that count: the log, a file pool, music streams. Red
   Alert's file pool keeps 4 more files open. Its mount with 32 files is in
   tanmatsu-redalert: main/main.c (not yet published when this was written).
5. Do not ask for hundreds without need. At mount the FAT layer allocates a
   table entry for each place. With `CONFIG_FATFS_USE_DYN_BUFFERS=y` (all six
   ports) each open file then gets a 4096-byte sector buffer, and a read-only
   file also gets the fast-seek link map (ESP-IDF `vfs_fat.c`, `ff.c`).

## Read speed: give the SD driver an aligned buffer

The SD controller can only DMA into a buffer that is aligned to the cache
line (128 bytes). For every other buffer the driver reads through the BSP's
bounce buffer of 2 KB (`host.dma_aligned_buffer`, `512 * 4` bytes): four
sectors per command. A 1990s engine reads into buffers anywhere in memory, so
almost every read takes the slow path.

| The engine reads with | Use | Copy from |
|---|---|---|
| stdio (`fread`) | `-Wl,--wrap=fread`: a read of 16 KB or more goes around stdio | tanmatsu-lara: main/fastread.c, `__wrap_fread()` (4c9d616). It has a mutex and a fallback to stdio. tanmatsu-redalert: port/trace.cpp, `big_read()` (1d1ff4c) is the first version, mixed with statistics. |
| `lseek()` + `read()` for each field | one aligned window on the archive, under the engine's read function | tanmatsu-shadowwarrior: port/sw_engine.c, `sw_tanmatsu_grp_read()` (one window for each open archive, 4 at most). tanmatsu-duke3d: port/duke_engine_tanmatsu.c, `duke_tanmatsu_grp_read()` (one window). |
| one big archive, opened again for each asset | a pool that keeps closed read-only files open | tanmatsu-redalert: port/filepool.c, `filepool_take()` (1d1ff4c) |
| many opens of files that are not there | a directory listing in RAM | tanmatsu-redalert: port/dircache.c, `dircache_missing()` (08cb968). One folder only: tanmatsu-duke3d: port/duke_tanmatsu.c, `known_missing()`. |

The `fread` wrapper, in order:

1. Allocate once: `heap_caps_aligned_alloc(128, 128 * 1024,
   MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)`.
2. `lseek()` the file descriptor (`fileno()`) to the `ftell()` position.
3. `read()` into the buffer at an offset of `position % 128`. FatFS reads up
   to the next sector boundary through its own cache, and the whole sectors
   after that straight into the buffer: the offset puts them on an aligned
   address.
4. `memcpy` to the caller, then `fseek()` the `FILE` to the new position.
5. On any error, let the real `fread` do the read, and log position and size.

The window: fill it from a file offset that is a multiple of 4096, with 16 KB
to 128 KB, and serve every read from it with `memcpy`. Then remove the
engine's own seek before each read: FatFS loads one sector on each seek, for
nothing. In Duke3D that seek cost "the 6 s wait at the first demo"
(tanmatsu-duke3d fcb608c). Give each open archive its own window when the
game reads from two archives in turn.

The pool: with `CONFIG_FATFS_USE_FASTSEEK=y` (all six ports) every read-only
open walks the whole cluster chain of the file (`f_lseek(file,
CREATE_LINKMAP)` in `vfs_fat.c`). Close the pooled files before any write,
remove or rename.

| What was measured | Before | After | Where |
|---|---|---|---|
| Red Alert, start of app to intro movie | 20.5 s | 7.0 s | commit text of tanmatsu-redalert 1d1ff4c: the `fread` wrapper, the pool, `Resolve_File` from the directory cache, and the SHA-1 change below. The cache of missing files (08cb968) was already in the 20.5 s. |
| Red Alert, start of app to main menu | 37.5 s | 18.9 s | same |
| Red Alert, one `fread` of 3,828,933 bytes | 1236 ms | 393 ms | badge log; the session's summary is "about 2.8 MB/s" against "about 10 MB/s" |
| Red Alert, all reads before the intro (10,428 KB) | 3.7 s | 1.6 s | badge log |
| Red Alert, all opens before the intro, with the pool | 3.0 s | 0.6 s | badge log |
| Red Alert, 572 opens of which 497 missing, with the directory cache of missing files | 4720 ms | 3552 ms | 08cb968, badge log |
| OpenLara, whole level load of LEVEL1.PHD | 1084 ms | 398 to 506 ms (398 in the release build) | badge log |

In a benchmark that reads the same file both ways, read with the fast path
first. The first read of a file is slower either way. OpenLara's benchmark
read stdio first and showed a gain of 3 to 4.4 times. Read fast first,
LEVEL3A.PHD took 767 ms against 957 ms for stdio.

The profile that found this showed the game waiting for the card, not using
the CPU. Measure before you change engine code.

## Start-up checks: do not read a whole archive to know what it is

- **Use a table of known file sizes in place of a checksum over the file.**
  Upstream Duke3D reads the whole GRP (44 MB) for a CRC-32 that tells the
  versions apart. The port takes the CRC from a table when the size matches,
  and reads only a file of an unknown size (tanmatsu-duke3d:
  port/duke_engine_tanmatsu.c, `known_grp[]`). That session reported about 3 s
  from app start to first picture. Shadow Warrior uses the same size table,
  but it does not read a file of an unknown size at all: that file is not
  identified (tanmatsu-shadowwarrior: port/sw_engine.c,
  `sw_tanmatsu_known_grp()`; the `grpscan.c` patch in
  components/shadowwarrior/CMakeLists.txt).
- **Say in the README what the size check cannot see.** The World Tour GRP
  has the size of the Atomic Edition and another CRC; the Duke3D port plays it
  as Atomic. A re-release of Shadow Warrior has a changed `SW.GRP` with the
  size of the original; that README warns against it.
- **A checksum the engine needs can run on the SHA accelerator.** Red Alert
  hashes each MIX archive with SHA-1: about 2 s of CPU at start-up (profile).
  The port gives the whole 64-byte blocks to the P4 accelerator with
  `esp_sha_dma()` (tanmatsu-redalert: port/sha_fast.cpp, 1d1ff4c). Copy three
  things: swap the bytes of the state words, because the accelerator keeps
  them big-endian; test the accelerator once against a software SHA-1
  (`use_hardware()`); fall back to `sha1_software()` when the test or a call
  fails.
- **Look for files the engine writes at every start.** Shadow Warrior's
  `grpfiles.cache` never matched, because on ESP-IDF `fstat()` gives no date
  and `stat()` does. Its `sw.log` is written without a buffer: one SD write
  for each line. Both are patched out (tanmatsu-shadowwarrior:
  components/shadowwarrior/CMakeLists.txt, the `grpscan.c` patch;
  port/sw_engine.c, `--wrap=buildsetlogfile`).

## Paths, case, and where files live

- **One folder for each game, and everything in it:** data, settings, saved
  games, and the debug log. The app makes the folder at first start, so the
  user has a place to copy to.
- **Add-ons and mission packs** are extra archives next to the main one. List
  the ones found on the card at start-up and let the player choose. A Build
  engine add-on is started with the engine's own group and script options
  (in Duke3D `/g` and `/x`), and its saved games go in a folder of their own,
  or they overwrite the main game's. Shadow Warrior lists the archives it
  knows by size and shows a picker (tanmatsu-shadowwarrior: `main/main.c`,
  11e5f4c). Duke3D's version, with a save folder for each add-on, is local
  and not tested on the badge (not yet published when this was written).
- **ESP-IDF has no working directory.** Wrap `fopen open opendir stat access
  unlink remove rename mkdir` with `-Wl,--wrap` and put the data folder in
  front of a relative path. Turn backslashes into slashes and remove a slash
  at the end: FatFS refuses `"dir/"` (tanmatsu-duke3d: port/duke_tanmatsu.c,
  `absolute()`; System Shock and Shadow Warrior wrap the same list).
- **FAT does not tell capitals from small letters, so an open needs no case
  handling.** A name list in RAM does: compare with `strcasecmp`
  (tanmatsu-lara: components/openlara/src/utils.h, the `fileList` lookup;
  `known_missing()` in Duke3D). An engine that finds the on-disk spelling by
  listing each directory at every open needs the cache: Red Alert's
  `Resolve_File` is wrapped to `dircache_resolve()` (port/trace.cpp).
- **An old settings file keeps old defaults.** A Descent pilot file from an
  older build kept the mouse and the joystick off. After a fix that changes a
  default, delete the file on the card or say so in the README. Shadow
  Warrior reads `swbadge.cfg`, so a DOS `SW.CFG` in the folder does no harm.

| Port | Folder in the app | Settings and saved games |
|---|---|---|
| OpenLara | `/sd/openlara`, or `TR2/` and `TR3/` in it | `cache/` in each game folder; the last game picked is in NVS |
| Red Alert | `/sd/redalert`, one folder for each CD in it | `REDALERT.INI` and saves in `/sd/redalert` |
| System Shock | `/sd/shock`, data in `res/data` and `res/sound` | `prefs.txt`, `keybinds.txt` and saves in `/sd/shock` |
| Descent | `/sd/descent` (`HOME` and `D1X_REBIRTH_HOME` point there) | `descent.cfg`, pilots and saves in `/sd/descent` |
| Duke Nukem 3D | `/sd/duke3d` | `duke3d.cfg` and saves in `/sd/duke3d` |
| Shadow Warrior | `/sd/shadowwarrior` | `swbadge.cfg`, `game0.sav` to `game9.sav` |

## The radio shares the SD/MMC controller

Keep the radio off until the game needs the network. The ESP-Hosted link to
the C6 radio is SDIO on the same SD/MMC controller as the card. With the link
up, Red Alert's SD reads stalled now and then for up to a minute: one 4 KB
read took 60 s, and the game froze in the intro or at "Please Stand By"
(tanmatsu-redalert 08cb968). The fix: switch the radio off before the SD
mount (tanmatsu-redalert: main/network.c, `network_radio_off()`), and start
it only when the player picks network play (`start_radio()`,
`network_join()`). The lobby is up about 8 s later.

The other five ports never start Wi-Fi and do nothing about the radio. Do not
blame the radio for every SD error: OpenLara switched it off while it chased
error 0x106, and that was not the cause.

## SD error 0x106: take the LP RAM out of the heap

Put this line in `sdkconfigs/general` of every port:

```
# CONFIG_ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP is not set
```

OpenLara and Shadow Warrior have it. tanmatsu-redalert, tanmatsu-shockolate, tanmatsu-descent and tanmatsu-duke3d
do not have it yet. Add it when you copy their sdkconfigs.

The option is on by default. It adds the LP RAM to the heap. The LP RAM is not
cacheable, and an SD buffer that malloc puts there fails its DMA. The log
shows `sdmmc_read_sectors_dma: sdmmc_send_cmd returned 0x106` and
`diskio_sdmmc: sdmmc_read_blocks failed (0x106)`. 0x106 is
`ESP_ERR_NOT_SUPPORTED`. OpenLara got it in run after run, usually after the
title level loaded again, also in a build without the fast reads. One clean
run with one title reload, and the playtester's "works fine", after the change supports the fix; thin evidence, and Shadow Warrior's runs since add to it (tanmatsu-lara
4c9d616). Shadow Warrior took the line over before it saw the error
(0f0d4c6). Which buffer landed in LP RAM was not found.

## Memory: internal RAM is the tight resource

PSRAM is large and slow. Internal RAM is small and is gone as soon as the
game runs. Free memory from the heartbeat line of two debug builds:

| Port and moment | Internal free (largest block) | PSRAM free (largest block) |
|---|---|---|
| Duke3D, before the engine starts | 330,679 (188,416) | 28,443,112 (28,311,552) |
| Duke3D, in a level | 64,967 (63,488) | 13,564,024 (12,845,056) |
| System Shock, in the first level | 64,751 (63,488) | 6,415,824 (4,128,768) |

The 64 KB that stays matches `CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL=65536`:
the game's small allocations have taken the rest. So allocate what must be
internal at start, and never free it. "The game fills internal RAM, so a
screen that is freed for another mode does not come back" (tanmatsu-duke3d:
port/sdl12_video.c, `INTERNAL_SCREEN_SIZE`).

| Keep in internal RAM | How | Evidence |
|---|---|---|
| The audio output block and the mix, resample and synth buffers | a static in the port's `audio.c`; `heap_caps_malloc(..., MALLOC_CAP_INTERNAL \| MALLOC_CAP_8BIT)` | see `audio.md` |
| The port's own statics, when the linker fragment moves the archive's `.bss` | name each port file with `(default)` in the mapping | tanmatsu-descent: components/dxx/linker.lf (468a499): `*` had moved the audio block to PSRAM against its own comment |
| The 8-bit frame the renderer draws into (76,800 bytes at 320x240) and the palette table | allocate at the first mode set | tanmatsu-duke3d: port/sdl12_video.c; tanmatsu-shadowwarrior: port/sw_layer.c, `internal_frame` |
| The stack of any task that touches flash or NVS | plain `xTaskCreatePinnedToCore()`: its stack is internal | tanmatsu-redalert: main/network.c, `network_join()` |

When hot buffers compete for internal RAM, give it out in this order:

1. The audio output block. In PSRAM it can click or drop out (`audio.md`).
2. The frame the renderer draws into. Every pixel of every frame is written
   there.
3. The palette table that turns the frame into screen pixels.
4. The next hottest buffer that is read or written for each pixel. Find it
   by measurement (frame time before and after the move), not by a guess.

| Put in PSRAM | How | Evidence |
|---|---|---|
| The engine's `.bss` and COMMON (Red Alert about 750 KB: 766,504 bytes of `.bss` in the native x86-64 build; Duke3D about 3 MB, Shadow Warrior about 5 MB) | a linker fragment with a scheme of its own: `bss -> extern_ram`, `common -> extern_ram`, and `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`. ESP-IDF's `extram_bss` scheme is in esp_wifi's fragment and is missing in a build without Wi-Fi. | tanmatsu-duke3d: components/duke3d/linker.lf |
| Large tables with start values (`.data`) | a compiler launcher that renames the sections and copies the start values from flash before the game task exists. Only worth it when `.data` is large: 176,875 bytes (about 173 KiB) in Shadow Warrior, 8,350 in Duke3D. | tanmatsu-shadowwarrior: components/shadowwarrior/tools/data_image_cc.py; port/sw_tanmatsu.c, `sw_data_image_add()` (11e5f4c) |
| The game task's stack | `xTaskCreatePinnedToCoreWithCaps(..., MALLOC_CAP_SPIRAM \| MALLOC_CAP_8BIT)`, or `stack_alloc_caps` in `esp_pthread_cfg_t` | tanmatsu-duke3d: port/duke_tanmatsu.c, `duke_tanmatsu_start()`; tanmatsu-lara: main/main.cpp |
| Every malloc of 512 bytes or more | `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=512` | sdkconfigs/tanmatsu of Red Alert, System Shock, Descent and Duke3D. Shadow Warrior uses 128. OpenLara does not set it and keeps the default, 16384. |
| The engine's own cache or zone | cap it. Duke3D: 12 MiB where upstream takes the size of all art files. Shadow Warrior: 14 MiB where upstream asks for 32 MiB and then 64 KB less until malloc works, which takes all PSRAM. | `DUKE_CACHE_SIZE`, `SW_CACHE_SIZE` in each component's CMakeLists.txt |
| Pictures, read windows, the log ring | `heap_caps_aligned_alloc()` or `heap_caps_malloc()` with `MALLOC_CAP_SPIRAM` | port/display.c, port/sdlog.c |

A task with its stack in PSRAM must not read or write flash: the cache is off
while flash is busy, and the stack is then out of reach. Red Alert's network
play "crashed, hung or never connected", in part because the Wi-Fi join read
the stored networks from NVS on the game task (tanmatsu-redalert 56ab0b2). It
now runs on a helper task with an internal stack of 8192 bytes.

### Find the big allocations before the first run with data

Two of the first failures on the badge were memory. A 1990s engine does not
always check what malloc returns, so the crash is a write through NULL.

1. Search the engine for loaders that read a whole resource and then copy it.
   System Shock's movie loader read the 14.4 MB intro and copied it: 29 MB
   needed, about 25 MB free. `memcpy` wrote to address 0. The port reads the
   resource from the card straight into the player's buffer
   (tanmatsu-shockolate: port/movie_tanmatsu.c, `__wrap_AfilePrepareRes()`,
   89cff77).
2. Search for buffers sized for a modern PC. Red Alert asked for a 12 MB
   sprite buffer plus 2 MB for each theater at "new game" and ran out of
   PSRAM. `--wrap=_Z27Check_Use_Compressed_Shapesv` as a no-op keeps the
   sprites compressed (tanmatsu-redalert: port/vc_tanmatsu.cpp, 41e2718).
3. Search for code that asks for less and less until malloc works. Besides
   the Shadow Warrior cache above, System Shock probes for memory at start
   and fails hundreds of mallocs on purpose.
4. Register `heap_caps_register_failed_alloc_callback()` and log size, caps
   and free memory. Limit it to 5 lines a second, or step 3 floods the log
   (tanmatsu-shockolate: port/shock_tanmatsu.c, `alloc_failed()`). Log free
   internal RAM, free PSRAM, the largest block of each and the game stack's
   low-water mark every 2 s (tanmatsu-duke3d: port/duke_tanmatsu.c,
   `heartbeat_task()`).

### Stack sizes that were needed

| Task | Stack | Why |
|---|---|---|
| Game (five ports) | 256 KB in PSRAM | Old engines put save games and tables on the stack. Shadow Warrior's `SaveGame` frame is 22 KB. Duke3D used under 13 KB of it in a level (249,248 bytes left), so 256 KB is a safe guess, not a need. |
| Game (OpenLara) | 64 KB in PSRAM | set with `esp_pthread_set_cfg()` |
| Audio, mixer only (Red Alert) | 4096, internal | |
| Audio with libADLMIDI, or stb_vorbis in a fixed arena, on it (Descent, Duke3D, Shadow Warrior, System Shock) | 12288, internal | see `audio.md` |
| Audio with the engine's mixer, stb_vorbis and dr_mp3 on it (OpenLara) | 16384, internal | stb_vorbis alone takes about 4 KB; a review before the first run found 6144 too small (tanmatsu-lara: main/audio.c) |

Find the large stack frames before the first run. Build the engine with
`-fstack-usage`, then sort the `.su` files by size. The Shadow Warrior port
found frames of about 49 KB in `OSD_ResizeDisplay`, 32.9 KB in `CON_Cache`
and 21.8 KB in `SaveGame` (RV32, -O2). A renderer that puts an array for each
frame on the stack (a span list, a column buffer) uses that stack at every
frame. Move such an array to a `static` buffer, and put it in internal RAM
or PSRAM by the order above. Then log the game stack's low-water mark.

## Put the game data on the card with a card reader

Ask the human at the start: "Is the SD card in a reader, or do I upload over
the badge link?" The badge link is slow (about 60 to 73 KB/s in the four
uploads below), and it holds the one badge for every
other session during the upload (see `shared-badge.md`).

| Way | Size | Time | Rate |
|---|---|---|---|
| `badgelink.sh fs upload`, OpenLara | 62 MB | about 16 min | about 62 KB/s |
| `badgelink.sh fs upload`, System Shock | 113 MB | 29 min | about 65 KB/s (the session estimated 60) |
| `badgelink.sh fs upload`, Duke3D | 44,356,548 bytes | 10 min 6 s | 73 KB/s |
| `badgelink.sh fs upload`, Shadow Warrior | 47,536,148 bytes | 10 min 48 s | 73 KB/s |
| Card mounted on the PC as a USB drive, Shadow Warrior add-ons | 61 MB | 20 s, with `sync` | the estimate for the badge link was about 14 min |

- After a copy to a mounted card: `sync`, compare the files with `cmp`, and
  ask the human to eject the volume. After an upload over the badge link:
  check the file sizes on the card.
- Game data never goes in the repository or the app package. `release.md`
  has the README rules.

## Symptom, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| "SD card not found" with a card in the badge, in a port with its own SD helper | second claim of LDO channel 4 is refused | `bsp_storage_mount()` (tanmatsu-lara e42255d) |
| `vfs_fat: open: no free file descriptors`; crash at the first screen | 10 open files at most | `bsp_storage_mount_advanced(..., N, false)` (tanmatsu-shockolate 89cff77) |
| Slow start-up and level loads; reads at about 3 MB/s | unaligned reads go through the 2 KB bounce buffer | `fread` wrapper or read window |
| A stall of seconds where the engine loads field by field | a seek before every read loads a sector | read from the window, drop the seek (tanmatsu-duke3d fcb608c) |
| Opens are slow with one big archive | fast seek maps the file at every read-only open | file pool (tanmatsu-redalert 1d1ff4c) |
| A pause before a sound, a song or speech | hundreds of opens of missing files, 5 to 15 ms each | name list in RAM (tanmatsu-redalert 08cb968; tanmatsu-lara b37dfb2) |
| Tens of MB are read before the first picture | checksum over each archive | size table; SHA accelerator |
| SD reads stall for up to 60 s; freeze at a loading screen, only with Wi-Fi up | radio link and card share one controller | radio off until network play (tanmatsu-redalert 08cb968) |
| `sdmmc_read_blocks failed (0x106)` | LP RAM is heap, an SD buffer landed there | `# CONFIG_ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP is not set` (tanmatsu-lara 4c9d616) |
| The link fails: internal RAM overflows | the engine's `.bss` is not in PSRAM | linker fragment with its own scheme (tanmatsu-redalert 7c39908) |
| "Out of memory" at new game; PSRAM falls in the heartbeat | an upstream buffer sized for a PC | wrap it away or cap it (tanmatsu-redalert 41e2718) |
| `Store access fault`, MTVAL 0, in `memcpy` when a movie starts | load a whole file, then copy it; malloc gave NULL | read straight into the final buffer (tanmatsu-shockolate 89cff77) |
| The log is flooded with failed allocations at start | the engine probes for memory | limit the logger to 5 lines a second |
| A buffer that must be internal is in PSRAM in the map file | `*` in the linker mapping moved the port's own statics | `(default)` entries (tanmatsu-descent 468a499) |
| Internal heap much smaller than in a sibling port | large `.data` stays internal | data image in PSRAM (tanmatsu-shadowwarrior 11e5f4c) |
| A crash or a hang where the game task reads flash or NVS | the task's stack is in PSRAM | helper task with an internal stack (tanmatsu-redalert 56ab0b2) |
| A log or `stdout.txt` on the card is 0 bytes after a crash | FAT writes the file size at `fsync()` or close | `fsync()` every 2 s and before restart (tanmatsu-duke3d: port/duke_tanmatsu.c, `game_messages_sync()`) |
