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
   tanmatsu-redalert: main/main.c, `mount_sd_card()` (60c5825).
   A debug build opens two more than the release build: the log and
   stdout. Quake II with a mission pack went past 10 that way, and the
   autosave and `config.cfg` were not written, with no message. A mount
   with 20 fixed it (annejan/tanmatsu-quake2 `main/main.c`, `MAX_OPEN_FILES`,
   07646db; on the badge). A table of open files in your own code is a limit too:
   `diagnostics.md`, "A stand-in on the PC must keep the real part's contract".
5. Do not ask for hundreds without need. At mount the FAT layer allocates a
   table entry for each place. With `CONFIG_FATFS_USE_DYN_BUFFERS=y` (all six
   ports) each open file then gets a sector buffer (512 bytes on the SD card),
   and a read-only file also gets the fast-seek link map (ESP-IDF
   `vfs_fat.c`, `ff.c`).

## Read speed: give the SD driver an aligned buffer

The SD controller can only DMA into a buffer that is aligned to the cache
line. Align to 128 bytes, for one reason: 128 covers either L2 line size.
The line is 64 bytes in most of these ports, whose L2 cache of 256 KB keeps
the default; tanmatsu-snes, tanmatsu-dethrace and tanmatsu-dosbox set the
128-byte line that the P4 also offers (ESP-IDF v6.0.2
`esp_system/port/soc/esp32p4/Kconfig.cache:23-41`). The SD host asks
`esp_cache_get_alignment()` for the line (`sd_host_sdmmc.c:455-480`), but
that function is private in ESP-IDF 6 (`esp_mm/include/esp_private/esp_cache_private.h:92`),
so a port uses the constant. For every other buffer the driver reads through the
BSP's bounce buffer of 2 KB (`host.dma_aligned_buffer`, `512 * 4` bytes):
four sectors per command. A 1990s engine reads into buffers anywhere in
memory, so almost every read takes the slow path. Writes too: the Amiga's
5.7 MB save state took seconds through `fwrite` from a plain PSRAM buffer,
and 1.5 s to write, 0.9 s to read, from
`heap_caps_aligned_alloc(128, ..., MALLOC_CAP_SPIRAM)` with `write()` and
`read()` (tanmatsu-amiga `components/port/port.c`, b4794e8; on the badge).
The buffer of a big `fwrite` needs the 128 too: unpacking 32 MB to the card
took 80.7 s (0.4 MB/s) with 512 KB writes from a 64-byte aligned PSRAM
buffer, and 10.9 s (3 MB/s, inflate included) from a 128-byte aligned one
(tanmatsu-dosbox `main/main.c`, `unpack_freedos()`, 9bac41d; on the badge).
Where all reads go through one file layer, put a few buffers there. Descent 3
asks for 12.4 million single bytes in a level load; four aligned buffers of
16 KB in `cfile/cfile.cpp` make 16,000 to 27,000 card reads of it
(annejan/tanmatsu-descent3 ff11507; PC only).
An engine that reads whole files into a buffer of its own needs no wrapper:
take that buffer from `::aligned_alloc(128, ...)`, with the size rounded up
to 128. GTA 3's longest stand-still while streaming went from 11.7 to 7.0 s.
picolibc has the function in `stdlib.h`, not as `std::aligned_alloc()`
(annejan/tanmatsu-gta, engine `rwcore/platform/FileHandle.hpp`, 2493666d and
f58d2920; build 18, on the badge).

| The engine reads with | Use | Copy from |
|---|---|---|
| stdio (`fread`) | `-Wl,--wrap=fread`: a read of 16 KB or more goes around stdio | tanmatsu-lara: main/fastread.c, `__wrap_fread()` (4c9d616). It has a mutex and a fallback to stdio. tanmatsu-redalert: port/trace.cpp, `big_read()` (1d1ff4c) is the first version, mixed with statistics. |
| `lseek()` + `read()` for each field | one aligned window on the archive, under the engine's read function | tanmatsu-shadowwarrior: port/sw_engine.c, `sw_tanmatsu_grp_read()` (one window for each open archive, 4 at most). tanmatsu-duke3d: port/duke_engine_tanmatsu.c, `duke_tanmatsu_grp_read()` (one window). |
| one big archive, opened again for each asset | a pool that keeps closed read-only files open | tanmatsu-redalert: port/filepool.c, `filepool_take()` (1d1ff4c) |
| everything, and you do not want to touch the engine | `-Wl,--wrap=sdmmc_read_sectors` with a read cache of 16 KB lines: the FAT's directory walks and 512-byte stream reads hit it | tanmatsu-xcom: port/sdcache.c, `components/openxcom/CMakeLists.txt:162` (a8f67af). On the badge UFO's start went from 52 s to 26 s, 58,685 hits to 1,484 misses (NOTES.md, build 4, 6ca9ded). |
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
remove or rename. Fallout's 300 MB `master.dat` took 68 ms an open, up to
1.3 s while other reads waited, and the engine opened it again for every
file in it: 4663 opens and 264 s of file time in 5 minutes of play. When
the engine's file code is not yours to edit, pool behind the C library:
`-Wl,--wrap=fclose` keeps up to 4 read handles of `*.dat`, and the next
`fopen(path, "rb")` of that path gets one back after `clearerr()` and
`fseek(f, 0, SEEK_SET)`. Result: 6.6 s of file time in 80 s of play, first
picture at 7 s instead of 15 s; the playtester: "a million times better"
(tanmatsu-fallout `components/fallout_port/port/fo_tanmatsu.cpp:561`,
`__wrap_fclose()`, and the `foreach(sym ...)` wrap list in
`components/fallout_port/CMakeLists.txt`, a2c5c46; on the badge).
ScummVM's Z-Vision does the same with its `.zfs` archives: it opens the
archive again for every member it reads
(`engines/zvision/file/zfs_archive.cpp`,
`ZfsArchive::createReadStreamForMember()`). There the pool keeps any read
handle of a file of 1 MB or more under `/sd`, up to 4, and replaces the
oldest idle one. A write closes the idle handles, and marks the ones in use
to close at their `fclose()`. `EMFILE` or `ENFILE` closes the idle ones and
opens again. In 5
minutes of Grand Inquisitor only 43 opens took over 5 ms (15 to 53 ms), and
the playtester called Nemesis's video "smooth as silk" (tanmatsu-scummvm
`components/scummvm/port/dircache.c`, `__wrap_fopen()`, `__wrap_fclose()`,
de0ae75; on the badge).
Kept handles count against the mount's open files, 10 with
`bsp_storage_mount()`, and a save's `fopen(..., "wb")` can then fail with
`EMFILE`. Fallout mounts with `bsp_storage_mount_advanced(...,
20, false)` and retries a failed `fopen()` after closing the idle handles
(tanmatsu-fallout `main/main.c:121`, `dat_files_close_idle()`, e631e61; not
proven on the badge: that save failure had another cause, `chdir()`, in
"ESP-IDF has no working directory" below).

A name that is not there costs about 10 ms per `stat()` or `access()`:
FatFS reads the whole folder. Fallout 2 asks for `patch000.dat` to
`patch999.dat` at start, 10 s; answer "not there" from a folder list read
once, cleared at any write, delete, rename or mkdir. One list for the top
folder is not enough: Fallout 2 also looks in `data/` first for every file
it then reads from `master.dat`, 1462 misses in 3 minutes of play. Keep a
list per folder under the game folder (up to 24, hashes of the lower-case
names, sorted, in PSRAM) and answer `fopen()` and `open()` for reading,
`stat()` and `access()` from them: file time 10 s in 2 minutes of play, was
92 s in 3 minutes (tanmatsu-fallout
`components/fallout_port/port/fo_tanmatsu.cpp`, `folder_names`,
`path_missing()`, f02202f; on the badge). Count `stat()` calls apart from
opens, or this time shows in no counter: Little Big Adventure 2 asked 482 times
before its first picture, about 6 s of a 7.1 s start. `strace` on the PC build found
it (annejan/tanmatsu-lba2 2f1f811, `components/lba2/port/lp_files.c`, `lp_stat()`;
on the badge). With one listing for each folder the engine was ready after 4.86 s
(NOTES.md, 05673a8; the first figure is a debug build's, the second a release build's). Engine code that finds
the case of each path part by reading folders does nothing useful on FatFS,
which ignores case: Fallout CE's `compat_resolve_path()` cost 13 s at
Fallout 2's start and is now a no-op (tanmatsu-fallout
`components/fallout2/CMakeLists.txt:60-67`, a2c5c46). When such code
starts its walk at `/`, every lookup fails: ESP-IDF has no file system at
`/` to open (only mount prefixes such as `/sd` match, `get_vfs_for_path()`
in ESP-IDF v6.0.2 `components/vfs/vfs.c:834-870`). Commander Genius's
`GetExactFileName()` does this (`GsKit/base/interface/FindFile.cpp:393-490`);
tanmatsu-keen replaces it with a `stat()`-only lookup
(`components/commandergenius/CMakeLists.txt:109-119`,
`port/keen_findfile.inc`, 9364174).

Two rules for such wrappers. Create their lock when the game starts
(`xSemaphoreCreateRecursiveMutex()`) and pass earlier calls straight
through: a C++ `std::mutex`, or anything made lazily, in a libc wrapper
that runs before the game sent Fallout's build 21 back to the launcher at
once, with no log and no crash record (`fo_tanmatsu.cpp:641`, a2c5c46).
And to find the slow calls, time
`fopen`, `open`, `opendir`, `stat` and `access` in the wrappers, log each
call of 5 ms or more, and put the totals in the heartbeat.

| What was measured | Before | After | Where |
|---|---|---|---|
| Red Alert, start of app to intro movie | 20.5 s | 7.0 s | commit text of tanmatsu-redalert 1d1ff4c: the `fread` wrapper, the pool, `Resolve_File` from the directory cache, and the SHA-1 change below. The cache of missing files (08cb968) was already in the 20.5 s. |
| Red Alert, start of app to main menu | 37.5 s | 18.9 s | same |
| Red Alert, one `fread` of 3,828,933 bytes | 1236 ms | 393 ms | badge log; the session's summary is "about 2.8 MB/s" against "about 10 MB/s" |
| Red Alert, all reads before the intro (10,428 KB) | 3.7 s | 1.6 s | badge log |
| Red Alert, all opens before the intro, with the pool | 3.0 s | 0.6 s | badge log |
| Red Alert, 572 opens of which 497 missing, with the directory cache of missing files | 4720 ms | 3552 ms | 08cb968, badge log |
| OpenLara, whole level load of LEVEL1.PHD | 1084 ms | 398 to 506 ms (398 in the release build) | badge log |

**Ask for 32 KB clusters.** FatFs splits direct transfers at cluster
boundaries, so small clusters mean many card commands. On a Tab5, a FAT32
volume with 512-byte clusters gave 795 KiB/s reads and 183 KiB/s synced
writes; the same card reformatted with 32 KiB clusters gave 11,963 and 2,074
(amcchord/M5Tab-Macintosh `SD_STABILITY.md:72-80`). Log `fs->csize` after
the mount, and tell the human how to format the card if the cluster is small.

**Never `setvbuf(f, NULL, _IONBF, 0)` a file you `fread`.** In ESP-IDF v6
the C library (picolibc) then uses a 1-byte buffer
(`esp_libc/src/picolibc/bufio_setvbuf.c:16-19`): about 0.05 MB/s in
tab5-pc, 55 KB/s in the Windows 95 port, "97% of wall clock waiting for
disk". In tab5-pc a buffered `fread` moved 512 bytes per card command and
gave about 1.1 MB/s; on the badge, Red Alert's stdio `fread` gave about
2.8 MB/s (table above). `read()` hands FatFs the whole request (about
10 MB/s). At 40 MHz 4-bit a card gave about 19 MB/s at
1 MB per command and 2.7 MB/s at 512 bytes; each command costs about 0.2 ms
before data moves (yejun/tab5-pc `docs/NOTES.md:93-107`;
winitboonkliang/windows95-esp32p4 `README.md:234-280`). Fast seek helps only
files opened read-only.

**One failed write ends a `FILE`.** ESP-IDF's FatFs layer does not retry, and
badge-bsp 2.0.3 adds no retry. After one failed SD write, every later read or
write on that `FILE` fails until it is closed and reopened, and clusters
taken before the failure leak: 45 lost clusters were counted with
`fsck.fat` on one badge (nullislandspace/tanmatsu-graceloader b953c33,
27b37ff; `main/sdcard_retry.c`). The card answered CMD13 as ready straight
after each failure, so a retry does no harm
(nullislandspace/tanmatsu-synthminer-grace `claudeplans/synthminer.md`,
F-116). A retry cannot fix 0x106: the same buffer address is refused every
time (F-147, `:8598-8606`). For a port: the SD log opens one `FILE` per run
and ignores `fwrite`'s result, so one glitch silences it for the rest of
the run (tanmatsu-duke3d: port/sdlog.c, `fopen` once at :165, `fwrite`
result ignored at :113; the other five ports have the same file). Reopen it
when a write fails.

In a benchmark that reads the same file both ways, read with the fast path
first. The first read of a file is slower either way. OpenLara's benchmark
read stdio first and showed a gain of 3 to 4.4 times. Read fast first,
LEVEL3A.PHD took 767 ms against 957 ms for stdio.

The profile that found this showed the game waiting for the card, not using
the CPU. Measure before you change engine code.

**Align where the sectors land, not where the read starts.** FATFS copies
the bytes up to the next sector boundary of the file position itself, and
DMAs the whole sectors to the destination plus that many bytes. A read
wrapper must put that address on a 128-byte boundary: with only the
destination aligned, Half-Life read 37.4 MB at 2.3 MB/s; with the head
counted, 6.6 MB/s (annejan/tanmatsu-halflife
`components/xash3d/port/hl_fastread.c`, `head_bytes()`, 15a6ca6; on the
badge; the human: "DMA only works in 128 byte blocks").

**Split a slow load into read, convert and build, and time a bare read of
the same file next to it.** GTA 3's streaming spent 75 to 80% of its time
reading, 16 ms a read however small, while the card gives 32 KB from
anywhere in the archive in 3.3 ms. The engine opened another file for
nearly each collision mesh: 370 opens in 300 frames. An `open()` on FAT is
a directory search plus, with `CONFIG_FATFS_USE_FASTSEEK`, a walk through
the file's whole chain. Keep the files you stream from open
(`bsp_storage_mount()` allows 10 open files; `bsp_storage_mount_advanced()`
takes the number), and give one thread all reads, with an urgent flag for
what the game waits for: a reader thread next to the game's own reads made
it slower while both opened files by turns. Reading the same 363 files
went from 5910 to 1573 ms (annejan/tanmatsu-gta, engine
`rwcore/platform/ReadAhead.cpp`, e64da338, `main/main.c`;
builds 27 to 30, on the badge).

**Count the openings of a large file too.** Elite Force opened its pak again for each file read in pieces:
about 20 ms each for paks of 45 to 560 MB, in no timer around the reads. `strace` on the PC shows them, 47 in one
load. One spare handle for each pak took 114 to 221 ms of a load to 25 to 42 ms, and loads became 0.3 to 0.9 s shorter
(annejan/tanmatsu-eliteforce v0.1.0, `FS_KeepHandle()` in `patches/engine.patch`; on the badge).

**Remember missing folders, not only missing files.** An engine that
looks for every resource as a loose file before its package makes one
`stat` for each, nearly all for a path that is not there, and each is a
FAT path walk of about 0.17 ms. A cache of missing files caught 648 of
6400 stats; with missing folders too, the stats that reached the card
fell from 8228 (1353 ms) to 2039 (376 ms). Empty the cache on every call
that can create a path (annejan/tanmatsu-halflife
`components/xash3d/port/hl_cwd.c`, fe6f65a; builds 24 and 25, on the
badge).
Failed `fopen()` calls are in no timer for reading: a preloaded library on the PC that prints each one showed up to 5,800
for one mission of Elite Force. Listing the folders beside the paks once left 0 to 8. On the badge that saved 0.3 to 0.45 s
a load, about a quarter of the time that was neither card nor unpacking, so measure after such a repair before you call it
the cause (annejan/tanmatsu-eliteforce v0.1.0, `FS_FolderIsThere()` in `patches/engine.patch`; on the
badge). In the same build two others gave
more: comparing curves only where their boxes meet took 4.7 s off one mission, and a save's picture of 12 KB for 262 KB took 0.7 to 1 s
off every start.

**Look a picture up by its name without the ending.** iortcw, the engine for Return to Castle Wolfenstein, tries up to six
endings for a picture that it does not find (tga, jpg, jpeg, png, pcx, bmp), and one load asked for 14,718 files in vain. One
file with all pictures, made on the PC and sorted by a hash of the name without its ending, together with the list of folders
above, left 121 (annejan/tanmatsu-rtcw v0.1.0, `R_FindReady()` in `patches/engine.patch`, `tools/convert.py`; counted
on the PC).

**An unpacker that works bit by bit can be the wait.** The Neverhood loads the animation for the first step of a walk again
in each room, 940 KB packed, and stands still meanwhile. ScummVM's `decompressDCL()` takes each code bit by bit; one
with tables is 4.6 times as fast on the PC. Check such a rewrite over every entry of the game (here 1,821, all with the same
bytes), and leave what it does not know to the old one (annejan/tanmatsu-scummvm v0.9.1,
`components/scummvm/port/neverhood_unpack.inc`; its time on the badge was not measured). Every entry matters: the first
version of such a rewrite for another game failed on 31 of 144 files, and the first level reads none of those (PC only).

### Count the bytes read, not only the instructions

Exult asks for 164 MB of reads at one start, for 18 MB of game data: each
seek refills an 8 KB stream buffer. Replay the `strace` log of a PC run
through a simulated LRU block cache before you write one: 1 MB of cache
brings the 164 MB down to 47 MB (annejan/tanmatsu-ultima7 44f9f4a, `scout/iocache.py`; PC only).

An engine with a stream factory takes such a cache without a change to any
reader. Exult has `U7set_istream_factory()`: with 1 MB of 4 KB blocks and a
read-ahead of 4 blocks the reads of a start fell to 31 MB (annejan/tanmatsu-ultima7
f0b20f3, `components/exult/port/u7_files.cc`; the 31 MB from NOTES.md; PC only).

**A cache smaller than one picture needs reads everything again for each picture, and nothing fails.** Dune 2000's main menu
needs 4.7 MB of pictures and the port held 3 MB: 705 to 822 ms a frame. Never drop what the last two pictures used, whatever the
limit is: 22 ms. Put the KB read from the card in each line of figures; in a menu that stands still it must be 0
(annejan/tanmatsu-dune2000 v0.1.0, `UiImage::need()` in `0006-menus.patch`, NOTES.md, "The menus"; on the badge).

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
- **Look for files the engine writes at every start, and for logs of its own.** Aliens versus Predator opened, wrote and closed
  a log file for every line, about nine lines a picture (annejan/tanmatsu-avp v0.1.0, `db.c`; read in the code). Shadow Warrior's
  `grpfiles.cache` never matched, because on ESP-IDF `fstat()` gives no date
  and `stat()` does. Its `sw.log` is written without a buffer: one SD write
  for each line. Both are patched out (tanmatsu-shadowwarrior:
  components/shadowwarrior/CMakeLists.txt, the `grpscan.c` patch;
  port/sw_engine.c, `--wrap=buildsetlogfile`).

A fingerprint of the game folders that decides "search for games again" must
hold the app's own hash too: a new version has engines for folders that were
there before (tanmatsu-scummvm beadc4c, `main/main.c`,
`game_folders_changed()`; not run on the badge).

**Test the first start with the whole game on the card**, not only with the
files of one level. Engines make lists of all levels at the first start.
OpenRCT2 read and deciphered each of 139 parks whole, up to 1.4 MB each: 61
s, once. The list needs only the first kilobyte, so the port now reads 16 KB
of each: 12.5 s. It shows a bar while a list is made (annejan/tanmatsu-rct 2f9e5e5,
`patch_engine.py`, SeaDecrypt.cpp, `rct_host_loading`; on the
badge).

Three more things that OpenRCT2's list of its own 2,144 objects taught
(annejan/tanmatsu-rct):

- **Open a level that was never opened before after each change of the data.**
  The card had the game's files in full and the engine's `object` folder still
  cut down for one park. The list showed 139 parks and only two could open
  (77e2fcb, NOTES.md, "The long badge slot"; on the badge).
- **An index job can do more in the game than in the engine's PC tool.** With
  graphics on, upstream loads every object's sprites while it makes the list:
  17 minutes and 200 MB written on the badge, then out of memory. The PC tool
  sets "no graphics" and takes 0.3 s. Run such a job on the PC with graphics
  on before the first start with all data. No field of the list came from a
  sprite, so the port no longer reads them (e502cf4, `gRctIndexing` in
  `patch_engine.py`; the fault on the badge, the fix PC only).
- **An index of files that do not change can be made on the PC and shipped.**
  When its check holds paths, make it at the badge's paths and with the same
  scan rules, and let the tool refuse a list with other paths: an engine that
  calls `realpath()` sees through a link, so bind the folder there
  (`bwrap --ro-bind`) or copy the data to `/sd/...`. The badge took such a list
  as up to date (`tools/make-openrct2-data.py`, f960662; the list on the
  badge, the tool PC only). How to ship it: `release.md`, "README and game
  data".

**The same holds for menus.** Old code may load a whole map to show its
title. SuperTux's menu of bonus levels stood still for about 4 s on the badge,
where a PC shows it at once; it now reads only the title (annejan/tanmatsu-supertux
94e29c5). Open every menu once on the badge and look at the
time.

**Look at every menu once for what the port left out**: a button whose picture file is missing becomes an empty box. And
take each data file away in turn and run a few short scripts: 142 files and four scripts took three minutes. An engine's own error
branch may never have run; one crashed there, so look for what led to it. Then do the opposite with exactly the files
that the README lists: an empty card folder, a first start, and two minutes in the title menu. A flying game reads its title
film only after a minute there. It first crashed without it, and later the port's own rule "a missing file ends the game" closed it
for a film that is optional (PC only).

**Count the opens for each file, also of a write.** Little Big Adventure 2 opens
its settings file 913 times to write it once, one open for each key. That is about
16 s at 18 ms an open, an estimate. Write such a file once, from memory
(annejan/tanmatsu-lba2 18026af, `tools/hook.c`, `SCOUT.md`; PC only).

## Paths, case, and where files live

- **One folder for each game, and everything in it:** data, settings, saved
  games, and the debug log. The app makes the folder at first start, so the
  user has a place to copy to.
- **`tmpfile()` has no folder on ESP-IDF.** Descent 3's work
  file is a named file in the game's folder there (annejan/tanmatsu-descent3 ff11507,
  `lib/packedblock.h`; build only).
- **ESP-IDF's VFS has no current folder.** `chdir` fails ("Function not
  implemented") and a relative path does not open. An engine that changes
  to its base folder and opens `./` needs its path functions wrapped
  (`--wrap=open,fopen,stat,mkdir,opendir,remove,rename,chdir,getcwd`;
  annejan/tanmatsu-halflife `components/xash3d/port/hl_cwd.c`, 2769e79; on
  the badge), or an absolute path for everything it writes: Crispy Doom
  saves to a relative path when its config folder is the folder of
  `argv[0]`, so pass `-savedir` (`src/m_config.c`, `M_GetSaveGameDir()`;
  tanmatsu-doom, from the code).
- **Add-ons and mission packs** are extra archives next to the main one. List
  the ones found on the card at start-up and let the player choose. A Build
  engine add-on is started with the engine's own group and script options
  (in Duke3D `/g` and `/x`), and its saved games go in a folder of their own,
  or they overwrite the main game's. Shadow Warrior lists the archives it
  knows by size and shows a picker (tanmatsu-shadowwarrior: `main/main.c`,
  11e5f4c). Duke3D's version has a save folder for each add-on
  (tanmatsu-duke3d: main/main.c, 2cdc783, v0.2.0). The Duke3D session
  tested it on the badge: each add-on in a first level, and saving and
  loading in Nuclear Winter.
- **Never write into `/sd/apps/<slug>`.** The launcher deletes that folder
  when it installs an update (see the base `tanmatsu` skill, Packaging).
  Settings and saved games go in the game's own folder. Supaplex reads a
  relative path from `/sd/supaplex` first and from its app folder second,
  and writes only to `/sd/supaplex` (tanmatsu-supaplex: port/sp_tanmatsu.c,
  `__wrap_fopen()`, be569d4).
- **ESP-IDF has no working directory.** Wrap `fopen open opendir stat access
  unlink remove rename mkdir` with `-Wl,--wrap` and put the data folder in
  front of a relative path. Turn backslashes into slashes and remove a slash
  at the end: FatFS refuses `"dir/"` (tanmatsu-duke3d: port/duke_tanmatsu.c,
  `absolute()`; System Shock and Shadow Warrior wrap the same list).
  Grep the engine for `getcwd` and `chdir` too. In ESP-IDF v6.0.2
  `getcwd()` always gives `/` and `chdir()` fails with `ENOSYS`
  (`components/esp_libc/src/realpath.c:111-125`). Fallout 2 CE adds its
  `data` folder to the search list only if `chdir()` into it works
  (`src/xfile.cc:533-551`, `xbaseOpen()`): `data/` was never searched or
  written, and saves failed with "Error saving game". Wrap both: `getcwd()`
  gives the game folder, `chdir()` succeeds for a folder and changes nothing
  (tanmatsu-fallout `components/fallout_port/port/fo_tanmatsu.cpp`,
  `__wrap_getcwd()`, `__wrap_chdir()`, e631e61; on the badge).
- **FAT does not tell capitals from small letters, so an open needs no case
  handling.** A name list in RAM does: compare with `strcasecmp`
  (tanmatsu-lara: components/openlara/src/utils.h, the `fileList` lookup;
  `known_missing()` in Duke3D). An engine that finds the on-disk spelling by
  listing each directory at every open needs the cache: Red Alert's
  `Resolve_File` is wrapped to `dircache_resolve()` (port/trace.cpp).
  A PC build on Linux does need the right case: there a plain `fopen()` in small letters made the music silent without
  a message. Log each file that does not open.
- **An old settings file keeps old defaults.** A Descent pilot file from an
  older build kept the mouse and the joystick off. After a fix that changes a
  default, delete the file on the card or say so in the README. Shadow
  Warrior reads `swbadge.cfg`, so a DOS `SW.CFG` in the folder does no harm.
- **`rename()` onto a name that exists fails on FAT.** FatFs `f_rename`
  gives `FR_EXIST`, and ESP-IDF's `vfs_fat_rename()` calls nothing else
  (ESP-IDF v6.0.2 `components/fatfs/src/ff.c`, `vfs/vfs_fat.c`). So "write
  a temp file, rename it over the old one" is not atomic on the card:
  rename, and when that fails remove the old file and rename again. On
  reading, take the `.tmp` when the real file is missing: a save that
  stopped half way (annejan/nurd-and-new-2026 `src/arcade.c`,
  `save_scores()`, `arcade_scores_file()`, v3.0.1; from the code).
  An engine that does not look at the result loses its settings without an
  error: OpenTTD wrote `openttd.cfg.new` and the old `openttd.cfg` stayed.
  No test saw it, because each test wrote its own settings file first. A
  `--wrap=rename` (when it fails and the source exists, remove the target and
  rename again) keeps a changed setting over a restart
  (annejan/tanmatsu-openttd e69d9d7, `components/openttd/port/plugin/tanmatsu_os.cpp`,
  `__wrap_rename()`; the fault in run 9, the fix in run 10, on the badge).
  Test "change a setting, start again, is it kept" on the badge: on a PC the
  rename works.

| Port | Folder in the app | Settings and saved games |
|---|---|---|
| OpenLara | `/sd/openlara`, or `TR2/` and `TR3/` in it | `cache/` in each game folder; the last game picked is in NVS |
| Red Alert | `/sd/redalert`, one folder for each CD in it | `REDALERT.INI` and saves in `/sd/redalert` |
| System Shock | `/sd/shock`, data in `res/data` and `res/sound` | `prefs.txt`, `keybinds.txt` and saves in `/sd/shock` |
| Descent | `/sd/descent` (`HOME` and `D1X_REBIRTH_HOME` point there) | `descent.cfg`, pilots and saves in `/sd/descent` |
| Duke Nukem 3D | `/sd/duke3d` | `duke3d.cfg` and saves in `/sd/duke3d`; an add-on's saves in `dukedc/`, `nwinter/` or `vacation/` in it |
| Shadow Warrior | `/sd/shadowwarrior` | `swbadge.cfg`, `game0.sav` to `game9.sav` |
| Supaplex | `/sd/supaplex`, or the freeware data that the app package puts in `/sd/apps/com.annejan.supaplex` | `SUPAPLEX.CFG`, `ADVANCED.CFG`, `PLAYER.LST`, the hall of fame and the saved game in `/sd/supaplex` |

## The radio shares the SD/MMC controller

Keep the radio off until the game needs the network. The ESP-Hosted link to
the C6 radio is SDIO on the same SD/MMC controller as the card. With the link
up, Red Alert's SD reads stalled now and then for up to a minute: one 4 KB
read took 60 s, and the game froze in the intro or at "Please Stand By"
(tanmatsu-redalert 08cb968). The fix: switch the radio off before the SD
mount (tanmatsu-redalert: main/network.c, `network_radio_off()`), and start
it only when the player picks network play (`start_radio()`,
`network_join()`). The lobby is up about 8 s later. ESP-Hosted's host side
still starts at boot, through a constructor (below); only the radio and the
join wait for network play.

The other five ports never start Wi-Fi themselves. OpenLara, like Red
Alert, still starts ESP-Hosted's SDIO host side before `app_main` (below);
whether a link to the C6 comes up was not checked. Do not blame the radio
for every SD error: OpenLara switched it off while it chased error 0x106,
and that was not the cause.

**Linking Wi-Fi starts ESP-Hosted's host side at boot, whether the game
uses it or not.** OpenLara and Red Alert depend on
`nicolaielectronics/tanmatsu-wifi`, which pulls in `esp-hosted-tanmatsu`
2.12.3~1. In the source tagged for that version, a C constructor calls
`esp_hosted_init()`, which brings up the SDIO transport and its four tasks
before `app_main`. It is always linked
(`WHOLE_ARCHIVE`) and guarded only by `CONFIG_ESP_HOSTED_ENABLED`
(Nicolai-Electronics/esp-hosted-mcu v2.12.3-1:
`host/port/esp/freertos/src/port_esp_hosted_host_init.c:17-21`,
`CMakeLists.txt:1,107,142`; the same lines are in the 2.12.3~1 package in
tanmatsu-lara's `managed_components`, hash as in its `dependencies.lock`).
The other four ports have the `ESP_HOSTED` lines in their sdkconfig but not
the component, so nothing starts. Two other projects saw this:

- A hand-made SD mount hung once a newer esp-hosted started the SD/MMC host
  in its constructor; the fix stubbed the host's `init` and `deinit`
  (Irak4t0n/HowBoyMatsu `DEVLOG.md:174-200`). One more reason to mount
  through the BSP.
- GraceLoader took ESP-Hosted out (nullislandspace/tanmatsu-graceloader
  f36011d). The synthminer plan file credits that with an end to SD errors
  and 42 KiB more internal RAM, where `idf.py size` predicted 3.7 KiB
  (nullislandspace/tanmatsu-synthminer-grace
  `claudeplans/synthminer.md:4377-4412`, F-116). The same file later
  corrects itself: the errors were 0x106, the buffer problem in "SD error
  0x106" below, and a later run on GraceLoader, still without Wi-Fi, failed
  again (F-147, `:8598-8606`). The RAM figure stands.

A port that needs no network should not link `tanmatsu-wifi` at all.

## Power management: the panel holds the clock up

All six ports set `CONFIG_PM_ENABLE=y` and `CONFIG_PM_DFS_INIT_AUTO=y`. With
no lock held, DFS drops the CPU to 40 MHz, and on the P4 PSRAM and flash
drop to a 20 MHz low-speed mode with it (ESP-IDF v6.0.2
`esp_hw_support/clk_utils.c:22-46`, `esp_pm/pm_impl.c:1043-1051`). The DPI
panel driver holds an `ESP_PM_CPU_FREQ_MAX` lock for the panel's whole life
"to ensure PSRAM bandwidth" (`esp_lcd/dsi/esp_lcd_panel_dpi.c:263-270`), so
once `bsp_device_initialize()` has made the panel, nothing slows down. Only
work before that call runs slow. In GraceLoader, a large SD read into PSRAM
(the app's ELF load) came back corrupted under DFS. GraceLoader then held
the lock for its whole run (nullislandspace/tanmatsu-graceloader 2d2f457,
`main/main.c:36-80`). It has since turned power management off, as the
launcher does (474a14d; kept off in d63be5d).
In a port: initialise the BSP before the first big read.

## SD error 0x106: take the LP RAM out of the heap

Put this line in `sdkconfigs/general` of every port:

```
# CONFIG_ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP is not set
```

OpenLara and Shadow Warrior have it. System Shock (096e856), Descent
(198c234), Red Alert (8c62ae8) and Supaplex have it too. tanmatsu-duke3d
does not have it yet. Add it when you copy its sdkconfigs.

The option is on by default. It adds the LP RAM to the heap. The LP RAM is not
cacheable, and an SD buffer that malloc puts there fails its DMA. The log
shows `sdmmc_read_sectors_dma: sdmmc_send_cmd returned 0x106` and
`diskio_sdmmc: sdmmc_read_blocks failed (0x106)`. 0x106 is
`ESP_ERR_NOT_SUPPORTED`. OpenLara got it in run after run, usually after the
title level loaded again, also in a build without the fast reads. One clean
run with one title reload, and the playtester's "works fine", after the change supports the fix; thin evidence, and Shadow Warrior's runs since add to it (tanmatsu-lara
4c9d616). Shadow Warrior took the line over before it saw the error
(0f0d4c6). Which buffer landed in LP RAM was not found.

**Which buffer, and a second region.** The P4 has two heap regions that SD
DMA cannot use: LP RAM (with the option above) and the 8 KB SPM, often
called TCM, at 0x30100000. SPM is always in the heap, no option takes it
out, and a plain `malloc` lands there once the main internal RAM cannot
serve the request (ESP-IDF v6.0.2
`heap/port/esp32p4/memory_layout.c:66-71,115`).
`esp_cache_msync()` returns 0x106 for an address in either region
(`esp_mm/esp_cache_msync.c:113-116`), and the SD driver gives up on the
transfer (`esp_driver_sdmmc/src/sd_trans_sdmmc.c:541-546`).

Portals, a game written for the badge, named the buffer. It made its own
message say which step failed and where FatFs's buffer was: "close e5 TCM".
FatFs takes a sector buffer for each open file with `ff_memalloc()`
(`fatfs/src/ff.c:3888`), which is plain `malloc` in v6.0.2 (v6.1.1 asks for
DMA memory first: `scaffold/size-and-make.md`) unless
`CONFIG_FATFS_ALLOC_PREFER_EXTRAM` is set
(`fatfs/port/freertos/ffsystem.c:18-28`; all six ports set it to `n`).
Reads failed, and writes failed at `fclose` with EIO, while 25 KB of
DMA-capable RAM was free (annejan/tanmatsu-portals-grace 6d4ef37). FatFs
also hands whole sectors of a read or write straight to the driver in the
caller's buffer, so a stdio buffer in SPM can fail the same way
(synthminer F-148, an inference).

Where a small block goes depends on `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL`
(`heap_caps_malloc_extmem_enable(limit)` sets the same limit at run time, with
no full build; annejan/tanmatsu-ultima7 27f8de9, `u7_tanmatsu.cpp`; on
the badge):
a block of that size or less stays internal (`heap/heap_caps.c:117`).
FatFs's per-file buffer for the SD card is one 512-byte sector
(`fatfs/src/ff.c:3888`, sector size from `diskio_sdmmc.c:102-103`). Shadow
Warrior sets 128, so these buffers go to PSRAM. The four ports at 512 and
OpenLara at 16384 keep them internal, so they can land in SPM (and, before
4c9d616, OpenLara's could land in LP RAM). OpenLara's logs did not show
the buffer's address, so which region held its failing buffer was not
found.

What worked, besides the LP RAM line:

- Portals wraps `fopen`: take every free SPM and LP RAM block with
  `heap_caps_malloc(..., MALLOC_CAP_SPM)` and `MALLOC_CAP_RTCRAM`, open the
  file, free them (annejan/tanmatsu-portals-grace `main/card.c:9-27`).
- GraceLoader 2.8.0 copies any buffer that is not cacheable or not aligned
  through an aligned buffer in its SD disk layer
  (nullislandspace/tanmatsu-graceloader 35b59e5; moved into a forked
  badge-bsp in 474a14d and back to `main/sdcard_retry.c` in d63be5d).
- **`CONFIG_FATFS_ALLOC_PREFER_EXTRAM=y`, one line in `sdkconfigs`: take this one.** FatFs's buffers then come from PSRAM. Jazz
  Jackrabbit 2 showed cause and repair on the badge, with `malloc(512)` at the same address, 0x30100240 in the SPM: a small file
  written and read three times with the internal RAM filled up gave 0 of 3 with `=n` and 3 of 3 with `=y`. Least free internal RAM
  and speed stayed the same (annejan/tanmatsu-jazz2 348e661, NOTES.md, `card_test()` in `components/jazz2/port/j2_badge.c`; v6.0.2).
  Three more games passed the same test at such an address, all 3 of 3: Prince of Persia (annejan/tanmatsu-pop 325cfa4), X-COM
  (annejan/tanmatsu-xcom 1cf37b6) and Red Alert, four times in one run (annejan/tanmatsu-redalert 43920e6). On the badge.

**The error comes and goes with the address.** The driver refuses a buffer in the SPM only when it lies on a 64-byte boundary
(`sd_host_check_buffer_alignment()` in `esp_driver_sdmmc/src/sd_host_sdmmc.c`). Any other one it takes for unaligned and copies, which works.
Heap blocks begin on any 4 bytes, so about one place in 16 fails: a build with the fault can run clean many times, and one clean
run proves no repair. A test has to place the buffer and log its address, and do it early: in Carmageddon, Descent 1 and 2, Duke
Nukem 3D and Tux Racer the SPM was already full at each test, `malloc(512)` gave PSRAM,
and the test showed nothing either way (annejan/tanmatsu-dethrace 615c372, NOTES.md; on the badge). And "50 KB of internal RAM free" does not rule the fault
out: that figure counts the 64 KB set aside for DMA, which `malloc()` cannot have. At risk is a port with
`CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL` at 512 or more and `PREFER_EXTRAM=n` whose internal RAM runs full.

The other symptom to know: a file that writes fine and fails at `fclose`.

## Memory: internal RAM is the tight resource

PSRAM is large and slow. Internal RAM is small and is gone as soon as the
game runs. Free memory from the heartbeat line of two debug builds:

| Port and moment | Internal free (largest block) | PSRAM free (largest block) |
|---|---|---|
| PicoDrive, first line of its record | 132,803 | 30,850,084 |
| Duke3D, before the engine starts | 330,679 (188,416) | 28,443,112 (28,311,552) |
| Duke3D, in a level | 64,967 (63,488) | 13,564,024 (12,845,056) |
| System Shock, in the first level | 64,751 (63,488) | 6,415,824 (4,128,768) |

For a memory budget take the first row, and count your own static tables and
display buffers against it. The Duke3D row is after that app's buffers: a scout
that took it for "free at the start" had 2 MB too little
(annejan/tanmatsu-picodrive docs/badge-runs/2026-12-26-sms-gg-record.txt, cbaf8ba;
on the badge).

The 64 KB that stays is the reserve of `CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL=65536`, a region of its own without
`MALLOC_CAP_DEFAULT`: `heap_caps_malloc()` with `MALLOC_CAP_INTERNAL` or `MALLOC_CAP_DMA` gets it, as drivers do, and `malloc()` never. The game's
small allocations take the rest and then go on in PSRAM, so they cannot use it up (`esp_psram_extram_reserve_dma_pool()`,
`heap_caps_malloc_default()`, ESP-IDF v6.0.2; with ScummVM's SCI games it stayed near 45 KB, on the badge). So allocate what must be
internal at start, and never free it. "The game fills internal RAM, so a
screen that is freed for another mode does not come back" (tanmatsu-duke3d:
port/sdl12_video.c, `INTERNAL_SCREEN_SIZE`).

**The reserve must fit in one free block, or the app never starts.** ESP-IDF
takes it before `app_main()` and calls `abort()` when it cannot: the badge is
back in the launcher within two seconds, with no log. The loop that should join
smaller blocks does not work on the P4: it asks for the size that
`heap_caps_get_largest_free_block()` gives, and the 64-byte alignment of DMA
memory puts that request in the next size class. What counts is the heap behind
the static data, from `_heap_start_high` to the L2 cache. It needs 70,512 bytes
for a reserve of 65536, 52,016 for 49152 and 35,632 for 32768 (chips before
revision 3, ESP-IDF 6.0.2). Rise of the Triad's test build had 320 bytes too
few and aborted at every start; its release build of the same code had 192 to
spare and started. The repair is
`CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL=32768`. After each build run the
`tanmatsu` skill's `scripts/check-dma-pool.py <build>/application.elf`, which
wants 8 KB to spare (annejan/tanmatsu-rott 838df9d, `tests/pool` against
ESP-IDF's own heap code; both on the badge).

| Keep in internal RAM | How | Evidence |
|---|---|---|
| The audio output block and the mix, resample and synth buffers | a static in the port's `audio.c`; `heap_caps_malloc(..., MALLOC_CAP_INTERNAL \| MALLOC_CAP_8BIT)` | see `audio.md` |
| The port's own statics, when the linker fragment moves the archive's `.bss` | name each port file with `(default)` in the mapping | tanmatsu-descent: components/dxx/linker.lf (468a499): `*` had moved the audio block to PSRAM against its own comment |
| The 8-bit frame the renderer draws into (76,800 bytes at 320x240) and the palette table | allocate at the first mode set, or make it a static array (below) | tanmatsu-duke3d: port/sdl12_video.c; tanmatsu-shadowwarrior: port/sw_layer.c, `internal_frame` |
| The stack of any task that touches flash or NVS | plain `xTaskCreatePinnedToCore()`: its stack is internal | tanmatsu-redalert: main/network.c, `network_join()` |

When the static data leaves little room, make the 8-bit frame a static array and
not a heap block. ESP-IDF takes the pool of
`CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL` out of the largest free internal block
at start (`esp_psram.c`, `esp_psram_extram_reserve_dma_pool()`, v6.0.2), so a
block of 80 KB may find no room later. A static array fails at the link, not on
the badge. Name its file `(default)` in the linker fragment, or it goes to PSRAM
(annejan/tanmatsu-rott bb25a4f, `port/tr_video.c`, `screen`; the static
frame ran on the badge, the failed allocation was never seen).

When hot buffers compete for internal RAM, give it out in this order:

1. The audio output block. In PSRAM it can click or drop out (`audio.md`).
2. The frame the renderer draws into. Every pixel of every frame is written
   there.
3. The palette table that turns the frame into screen pixels.
4. The next hottest buffer that is read or written for each pixel. Find it
   by measurement (frame time before and after the move), not by a guess.

**What a PSRAM miss costs, measured on the P4.** A load that misses the
cache costs 226 to 232 cycles, about 630 ns under load, and the core keeps
only one miss in flight: software pipelining and hand-scheduled assembly
gained nothing (raoulh/esp_duke
`docs/done/T14.4-rasterizer-feed-the-core.md:80-90`, the author's
benchmark). On a rev 3.1 chip at 400 MHz with a 128 KB L2, a buffer that
fits the L2 reads at 469 MiB/s and writes at 717; past it, 118 and 86, and
a copy runs at 57 (midworld/gpsp-esp32
`tests/p4-simd-smoke/README.md:20-22`). The badge builds for revisions
below 3, runs at 360 MHz and has a 256 KB L2. Expect lower peak rates, and
the drop near 256 KB rather than 128 KB (not measured on the badge).

**Small hot tables need internal RAM more than big buffers do.** Others
measured this:

| Moved to internal RAM | Effect (the author's figures) | Source |
|---|---|---|
| A quarter-resolution depth plane, 188 KB | 178 to 122 ns a pixel; 10.22 to 12.36 fps walking | nullislandspace/tanmatsu-synthminer-grace `claudeplans/synthminer.md:4143-4175`, F-67 (2125630) |
| Sort keys, in place of sorting 40-byte records in PSRAM | `qsort` had gone from 12.4 to 17.3 ms when the records moved to PSRAM | same file, F-67 |
| The Build engine's per-pixel globals (`asm1` to `asm4`, `ylookup`, `vplce`) | part of 14.4 to 19-21 fps at 640x480, with the other renderer changes | raoulh/esp_duke `docs/done/T7.6-rasterizer-optim.md` (f4af9e9) |
| Textures | none: 36.0 ms against 35.7 and 37.0 | synthminer F-38 (`:3721`) |
| An emulator's data, then 26 KB of its code | 19.08 to 18.92 ms, then 18.46 | adafruit/Adafruit_Retro_Metro `extras/DEVNOTES.md:1339-1348` |
| Hot code in the 8 KB SPM (TCM) | slower: CPU 0.360 and Graphics 0.266, where the unmodified build scores 0.804 and about 0.49; the author: "code in TCM runs far slower than code in cached internal RAM" (the report does not say which build the run was compared to) | amcchord/M5Tab-Macintosh `EMULATOR_PERFORMANCE.md:503`, `PERFORMANCE_REPORT.md:96,113-114` |

esp_duke moved those globals without touching the linker fragment, which
works per object file and cannot pull single symbols out of `engine.o`:
define them with an initialiser in a port file. Under `-fcommon` that
definition wins over the engine's tentative one, and the port file's
`.bss` stays internal (`components/duke_platform/esp_hot_globals.c:1-45`).
`scaffold/patching.md` lists this with the other ways to change an engine from
outside.

One warning from synthminer: a struct under 2 KB in PSRAM, swept tens of
thousands of times a frame, went from 1.28 to 160 ms once a stall set in,
while the code beside it barely moved (F-108, `:4707-4740`). Before you put
a whole engine's `.bss` in PSRAM, find its small hot tables.

**Lower the malloc threshold before you add internal buffers.** A second
OpenLara port on the P4 kept the default `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL`
of 16 KB; the engine used up internal RAM while parsing a level, the SD
driver failed with "allocate_dma_buf: not enough mem", and a corrupt read
ended in `std::bad_alloc` (alexkid77/openlara_esp32p4
`sdkconfig.defaults:4-11`). It went to 0 with a 64 KB reserve.
tanmatsu-lara still keeps 16384.

**Watch the largest free block, not only the total.** An upstream wanted
4.1 MB in one block. After the title screen it had 1.15 MB of PSRAM free,
but the largest block was 576 KB (Octo-o-o-o/m5stack_tab5_jinyong
`docs/HANDHELD_PORT_PLAYBOOK.md:158-160`, `:520`). Its save path held four
copies of a 4.5 MB save at once, 13 MB at the peak (`:436-441`). Read the
largest block once, when you need it, not in the heartbeat (`diagnostics.md`,
"The SD log", bullet "Log a heartbeat every 2 s").

**Take the match's picture memory before the level loads, and keep it.** Total Annihilation freed its frame of the menus'
size after the load and asked for the larger one of the match: no room for 384,056 bytes with 3.1 MB free, because the loaded
level had left the heap in pieces. It shows only when menus and game have different sizes (annejan/tanmatsu-bytetactics
v0.1.5, `ta_frames_reserve()` in `ta_screen.cpp`; the fault on the PC with the badge's heap, the repaired program on the badge).

**A wider picture costs more than its frames.** The same engine sizes a cache by the picture: 800x480 in place of 640x480
took 499 KB at the lowest point on the badge, 507 by arithmetic. Count every allocation that depends on the size, and add the
difference to the memory checks that were tuned at the old one (61f3064, `LargerPicture()` in `ta_map_load.cpp`).

| Put in PSRAM | How | Evidence |
|---|---|---|
| The engine's `.bss` and COMMON (Red Alert about 750 KB: 766,504 bytes of `.bss` in the native x86-64 build; Duke3D about 3 MB, Shadow Warrior about 5 MB) | a linker fragment with a scheme of its own: `bss -> extern_ram`, `common -> extern_ram`, and `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`. ESP-IDF's `extram_bss` scheme is in esp_wifi's fragment and is missing in a build without Wi-Fi. | tanmatsu-duke3d: components/duke3d/linker.lf |
| Large tables with start values (`.data`) | a compiler launcher that renames the sections and copies the start values from flash before the game task exists. Only worth it when `.data` is large: 176,875 bytes (about 173 KiB) in Shadow Warrior, 8,350 in Duke3D. | tanmatsu-shadowwarrior: components/shadowwarrior/tools/data_image_cc.py; port/sw_tanmatsu.c, `sw_data_image_add()` (11e5f4c). In a C++ engine a constructor may change that data, so copy it before them: `.init_array.00200`, and `sw_data_image_add()` copies at once (annejan/tanmatsu-avp v0.1.0) |
| The game task's stack | `xTaskCreatePinnedToCoreWithCaps(..., MALLOC_CAP_SPIRAM \| MALLOC_CAP_8BIT)`, or `stack_alloc_caps` in `esp_pthread_cfg_t` | tanmatsu-duke3d: port/duke_tanmatsu.c, `duke_tanmatsu_start()`; tanmatsu-lara: main/main.cpp |
| Every malloc of more than 512 bytes | `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL=512` | sdkconfigs/tanmatsu of Red Alert, System Shock, Descent and Duke3D. Shadow Warrior uses 128. OpenLara does not set it and keeps the default, 16384. |
| The engine's own cache or zone | cap it. Duke3D: 12 MiB where upstream takes the size of all art files. Shadow Warrior: 14 MiB where upstream asks for 32 MiB and then 64 KB less until malloc works, which takes all PSRAM. | `DUKE_CACHE_SIZE`, `SW_CACHE_SIZE` in each component's CMakeLists.txt |
| A pool sized for the worst level | every level pays for it. Give it the size a common level needs and let it go on in pieces of the heap: the lowest free PSRAM of Elite Force's tour went from 1.30 to 2.09 MB (on the badge). | annejan/tanmatsu-eliteforce v0.1.0, NOTES.md |
| The same pool while a level loads | it lies empty then, and the load needs large blocks for a moment. Smaller than most levels need is better: 8.5 in place of 13 MB in Return to Castle Wolfenstein leaves 4.5 MB more at the start of a level. In a memory table count the whole pool, not the used part: by the used part `dam` fitted, with the whole pool it needed 33.5 MB (PC). But each piece needs a hole of its size: with pieces of 64 KB the third level of a run stopped with 4.26 MB free (on the badge), so let a piece be smaller when no such hole is left. | annejan/tanmatsu-rtcw v0.1.0, `Hunk_AllocPiece()` in `patches/engine.patch`, `RT_HUNK_MB`, NOTES.md |
| Pictures, read windows, the log ring | `heap_caps_aligned_alloc()` or `heap_caps_malloc()` with `MALLOC_CAP_SPIRAM` | port/display.c, port/sdlog.c |

A task with its stack in PSRAM must not read or write flash: the cache is off
while flash is busy, and the stack is then out of reach. Red Alert's network
play "crashed, hung or never connected", in part because the Wi-Fi join read
the stored networks from NVS on the game task (tanmatsu-redalert 56ab0b2). It
now runs on a helper task with an internal stack of 8192 bytes.
Internal flash (`/int`) counts as flash: ScummVM's scan of its engine folder
in `/int/apps/<slug>/engines` crashed at start, with an assert in
`spi_flash_enable_interrupts_caches_and_other_cpu` and then an illegal
instruction. The scan and the load now run on a short task with its stack in
internal RAM while the game task waits (tanmatsu-scummvm c52d5e8).
The launcher's volume in NVS is flash too: Forsaken read it on the game task and died of an
'Illegal instruction' with SP at 0x48... (the assert on the stack in
`spi_flash_disable_interrupts_caches_and_other_cpu()`, ESP-IDF v6.0.2 `cache_utils.c:126`, is silent). Read such values in
`app_main()` right after `nvs_flash_init()` and hand them over (annejan/tanmatsu-forsaken c742672, `f_launcher_volumes()`;
on the badge). Reading a constant from mapped flash is no such command, and is safe.

**Look for such calls after each link.** Read `objdump -d` of the ELF as a graph of calls, start at the function of the
task with the PSRAM stack, and stop the build at a way to `nvs_*`, `esp_partition_*`, `esp_flash_*`,
`esp_ota_*` or `spi_flash_mmap*`: half a second for 3,583 functions. Calls through tables of pointers are not seen, the VFS
among them, so it finds faults and proves nothing (annejan/tanmatsu-forsaken c7ed18d, `tools/check-flash-calls.py`;
PC only).

`CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL` sends every `malloc()` below its
value to internal RAM. With 16384, a 3D demo's many small mesh arrays took
about 200 KB of it; `heap_caps_malloc()` with `MALLOC_CAP_SPIRAM` in the
two loaders raised free internal RAM from 48 KB to 256 KB
(annejan/ponycamp-demo-2027 `src/scene.c:20`, `src/proc.c`, 2ba7468; on the
badge). C++ static constructors allocate under the same rule, before the
main task exists: `symptoms/2-boot-loop.md`.

**Free internal RAM that is the same number in every level, below the reserve,
means that small blocks have filled the rest.** Rise of the Triad with the value
128 had 50,399 bytes free in each level: only the 64 KB pool for DMA was left,
and the drivers had taken from it. `heap_caps_malloc_extmem_enable(0)` before
the game task starts sends every later `malloc()` to PSRAM first: 75,943 free,
at least 70,187 in the whole run, still 35 pictures a second (annejan/tanmatsu-rott
5d643fa, `port/badge/tr_tanmatsu.c`, `tr_tanmatsu_start()`; on
the badge). The same build also lost the heartbeat task with its stack of 6 KB,
so not all of the gain is from the limit.

Short-lived decode buffers in the same heap as level data cut it into
pieces. Half-Life's level loads failed with 1.9 MB free over three heaps;
a heap of their own for pictures and their files (768 KB, sized from the
heartbeat's least-free value) fixed them (annejan/tanmatsu-halflife
`patches/xash3d-fwgs/0041` to `0043`, builds 50 to 53; on the badge).

**Small blocks that stay for good cut the room of a level into pieces. Give the engine one heap of its own, with nearly
all PSRAM, before it starts.** Settings, names and texts between server and client came to lie between the large blocks
of a level and stayed when it went. Return to Castle Wolfenstein crashed at its third level; the PC's model of the heap
had 7.44 MB free there, and 1.54 MB in one piece at the most. A small heap for all requests up to 1,100 bytes
(`multi_heap_register()` on one block of 192 KB; without a lock, so for one task only) repaired that, but not the next
run: it stopped in its third level with 4.26 MB free and 49 KB in the largest block. The badge had 2.8 MB in one piece
after its first level, where the model had 10.7, because some 20 KB of small blocks that are not the engine's stay too:
buffers of open files, the USB host, semaphores. Now one block of 25.4 MB is the heap of the engine, the game and the renderer, and
0.98 MB is left for all others. The largest block was then 11.0 MB after each of the first four levels and 7.9 MB after
the fifth. The level that had failed loaded, and one run made six loads of levels and four saved games, with 0.94 MB
free at the least. `new` in a C++ file goes past a heap that macros put in the place of `malloc()`: the paths of the
cameras left some 650 blocks in the system's heap until those files got an `operator new` of their own. A later run of
eight levels had 11.0 MB in one piece after each of the first seven. A level that needs one large block still needs it whole: log the largest block after each level, on
the badge (annejan/tanmatsu-rtcw v0.1.0, `ef_small.c` and `ef_heap.c` in `components/engine/port`, NOTES.md;
  on the badge but for the model).

### Find the big allocations before the first run with data

**Give each part a budget of internal RAM, and count the static arrays in it.** A demo of six parts had 130 KB of tables in `static` arrays, each "only a few KB": 21 KB of internal RAM was left and the audio task could not be made, so the film played without sound. Code marked for internal RAM counts too (61 KB there). Count with `riscv32-esp-elf-nm -S --size-sort -l app.elf` (types b, B, d, D) and `.iram1.*` in the map file. A part that takes work room at the start must fail loudly on NULL, and the app's allocator must log each NULL with the size asked and what was free: `if (!p) return;` in a generator gives a wrong picture and no message. Count the peak of PSRAM during the start, not what is free after it: the peak was 5.5 MB over the end state (annejan/tanmatsu-first-light `main/main.c`, `plat_big()`, `src/land.c`, `rivers()`, and NOTES.md, 03:36 and 04:25; 4f57bbc; on the badge).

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
   internal RAM, free PSRAM and the game stack's low-water mark every 2 s
   (tanmatsu-fallout: components/fallout_port/port/fo_tanmatsu.cpp,
   `heartbeat_task()`, a2c5c46). Not the largest block:
   `heap_caps_get_largest_free_block()` walks the heap with interrupts off,
   and called every 2 s it made Fallout's panel blink (`diagnostics.md`,
   "The SD log", bullet "Log a heartbeat every 2 s"). Duke3D's
   `heartbeat_task()` still calls it: remove those calls if you copy it. The largest-block numbers in this
   file were taken that way; take one once, when you need it.
5. Count static tables by what they hold, not only by size: dump them in play and count the 64-byte lines that are not zero. One
   PC client had 81 MB of tables with 5 MB in use (PC only).
6. Look for data that nothing names before you invent a smaller form. In one level of an id Tech 3 game 37% of the
   planes were used by no brush and no node (PC only).
7. An array may be as large as its index type only because the original reads past its end. Give it its true size and an
   accessor whose `operator[]` sends every index past the end to one spare, empty element. A type in place of the
   pointer lets the compiler find every use. That saved 10.5 MB in one engine (PC only).
8. Before you look for a leak because a start through the menu leaves less memory than a start by a script, list the large
   blocks of both with their callers. The script's start may never load the sounds.

Three more places to look. An engine's `.bss`: doomgeneric's 225 KB
(`visplanes` 85 KB, `openings` 40 KB, `ticdata` 20 KB) left 49 KB of
internal RAM, and the app went back to the launcher before it mounted the
card, with no log; with the `.bss` moved by a `linker.lf` and the 64 KB
game stack in PSRAM it ran (annejan/tanmatsu-doom `shootout/doomgeneric`,
4237296; on the badge, by its NOTES.md). A heap that is
free but in pieces: dump it by allocation site when a big block fails.
Xash3D's zone header holds the file, line and pool of each block, and
`multi_heap_walk` and `heap_caps_walk` visit them: 53 small sprite blocks
and a 1.5 MB entity array kept a 2.62 MB map out of 9.9 MB free
(annejan/tanmatsu-halflife `components/xash3d/port/hl_arenas.c`, f350182;
build 31, on the badge). And textures: keep paletted ones paletted. 7730
of GTA 3's 8180 textures are 8-bit, and the median one has no index above
15: keep the indices and a palette cut after the highest index used
(tanmatsu-gta engine commit e9d8ed95, `rwcore/loaders/LoaderTXD.cpp`,
`tools/pal_stats.py`; host only).

**Memory in play, not at the spawn point:**

- **Give a buffer that is allocated whole in play its measured size.** A
  save right after a load passes, because the heap still has its big block;
  the player's save some minutes later stops the game. Half-Life reserved
  1 MB for a save, and the biggest of 229 levels needs 247 KB
  (`SAVE_HEAPSIZE`, 512 KB since 0.1.2; annejan/tanmatsu-halflife NOTES.md,
  "The stop in Opposing Force"; on the badge).
- **Free what can be made again before the engine gives up.** At such a
  stop 2.2 MB was free and the biggest piece was 358 KB, while idle sounds
  held 979 KB. Patch 0057 frees the sounds that no channel plays and tries
  again (build 71, on the badge). Patch 0058 lends the renderer's surface
  cache to the save (build 72): `of4a2` to `of4a3` and back, with saves,
  passes on the badge, and three save buffers came from that cache.
- **Read big objects through a window.** After a few levels the PSRAM has
  no big block left: Unreal's 6.36 MB level object ended in `bad_alloc`.
  Objects over 256 KB now go through a 64 KB window (annejan/tanmatsu-unreal,
  engine `Package/ObjectStream.h`; version 33, on the badge).
- **A cache that gives memory back from the `new_handler` must be reached.**
  A container with its own `malloc` (SurrealEngine's `Array`) skips the
  handler: call it and retry, as `operator new` does. And `x = {}` on a
  class with `operator=(std::initializer_list)` keeps the capacity, so a
  cache that "frees" that way gives nothing back (engine `Utils/Array.h`,
  9474c5d7; versions 31 and 39, on the badge).
- **Measure a 3D engine while the camera goes over the whole map.** Unreal's
  NyLeve took 22.7 MB at the spawn point and 31.8 MB at the peak of a tour
  (annejan/tanmatsu-unreal; on the PC). Its levels also hold a Brush
  actor with polygons for each editor brush, which the game does not need.
- **Watch the memory of a match over minutes, not only after the map
  load.** SurrealEngine never freed an actor before the level ended (its
  `GC::Collect()` is commented out), and each shot, effect and sound is an
  actor. The port frees deleted actors between frames, 100 at a time, after
  it has cleared what still points to them. Their names are used again,
  because names are never freed (annejan/tanmatsu-unreal, engine
  `Package/PackageManager.cpp`, `FreeDeletedActors()`, 6dddf364 and
  76119f29; on the PC, the pause on the badge: 41 to 52 ms for 100).
- **Look for a cache that nobody empties.** Search for the engine's `uncache()`
  or `free` of single entries and for who calls it. Ultima VIII's engine keeps
  every shape with all its frames until it stops. All shapes of Crusader: No
  Remorse are 68 MB, the hero alone 6 MB. A short test does not show it: visit
  many levels with the engine's own cheats (`MainActor::teleport` here) while a
  preloaded library counts the heap, 23.6 MB on the first map and 28.8 MB nine
  maps later (tanmatsu-scummvm c8293c0,
  `ultima8/gfx/shape_archive.cpp`, NOTES.md (not published); PC only). The repair is a store
  that reads on first use ("Cutting an engine that holds everything").
- **Run a memory test until the last bot has joined and a match has
  ended.** A Quake III map that played for 600 frames ran the zone out at
  frame 2000, when a bot joined. The peak was in parsing, not in what
  stays: the bots' files are read with a token of 1 KB for each word of
  each `#define`, 0.5 MB of the zone for a moment. The longest string in
  them has 135 characters; the token is now 384 (annejan/tanmatsu-quake3
  `patches/0019-shorter-tokens-for-the-bots-scripts.patch`, af0d47e; builds 11 to 13, on the badge).
- **A test with a smaller budget must print the budget it got.** Quake
  III raises a hunk size below its minimum to that minimum and goes on
  (`Com_InitHunkMemory()`, `nMinAlloc`), so a run that asked for less
  tested more (annejan/tanmatsu-quake3 NOTES.md; on the PC).
- **Look for tables sized for the worst case of each element.** Quake
  III's bot library reserved 32 areas for each link between two areas,
  where few links have any, and kept a table of travel times between each
  way into an area and each way out: 1 MB on most large maps, 3.4 MB on
  q3ctf2, for a few KB of use. Count first and then allocate, and compute
  the travel time where the search reads it (annejan/tanmatsu-quake3
  `patches/0021-compute-the-bots-travel-times.patch`,
  `0022-room-for-the-areas-the-bots-pass.patch`, feecc56; on the badge).
- **A loader that keeps the whole map file while it fills its own
  memory needs both at once.** Quake III's renderer held the .bsp (up to
  8 MB) while it filled the hunk. It now reads the lumps that each step
  needs, in five passes at most, and loads the textures before the largest
  lump: q3dm7, out of hunk before, plays with 4 bots (annejan/tanmatsu-quake3
  `patches/0016-the-renderer-reads-a-map-in-parts.patch`, c02cf52; build 11, on the badge).
- **libjpeg 9 starts with `scale_num` and `scale_denom` at 8, not 1**
  (`jdapimin.c`, the block size). To unpack a picture at half size or
  less, set both: `scale_denom = 2` alone gives a picture four times as
  large. Quake III sets both to 1 and doubles `scale_denom` until the
  picture is no larger than the texture limit (annejan/tanmatsu-quake3
  `patches/0006-jpeg-no-larger-than-the-texture-limit.patch`, jpeg-9f; on the PC).
- **A second core that reads from an archive needs its own `open()`.**
  Xash3D gives all files of a PAK one shared handle and seeks before each
  read (annejan/tanmatsu-halflife `components/xash3d/port/hl_fsfile.c`,
  7168762; on the badge).

**An engine that turns 16-bit files into 32-bit pixels at load can keep them 16-bit behind an unchanged 32-bit colour type.** Change the storage type only in the loader and the blitters; a colour that the game passes around stays 32 bits. Julius mallocs about 52 MB of pixels where the badge has 28; with RGB565 storage, force-included into the files that touch stored pixels, 17 MB (the pictures 13.4 MB; annejan/tanmatsu-julius `components/julius/port/jl_pixel.h`, 739913e; build 1 ran on the badge with 6.5 MB free in the city).

### Before you cut memory, make a table of every level

Load every level on the PC, headless, under an `LD_PRELOAD` that counts the
bytes that are allocated at the same time. Take two limits from levels that
were tried on the badge: the largest that fitted and the smallest that did not;
between them is "unknown". For RollerCoaster Tycoon 2 that took 6 minutes for
196 parks and said that 13 of the 139 Classic parks fitted, where six tries on
the badge had said "half". `heaptrack` on one large park then names the call
sites at the peak (annejan/tanmatsu-rct 7085b5e, `tools/host/park-memory.sh`,
`heap-peak.c`; the limits are from the badge, the table is PC
only; blocks in pieces are not in the model). Walk the whole campaign in one run as well: a
leak of a few MB a level does not show when each level is loaded alone ("Free memory falls by the same
amount at each load", below). In an id Tech engine count hunk, zone, C heap and static tables in one number at
every allocation, and keep the highest moment: Elite Force's peak was 0 to 7 MB above its figure in play
(annejan/tanmatsu-eliteforce v0.1.0, `host/stats.c`; the figures, `docs/steps.txt`, are not published; PC only).

**A tour's peak is not the bound of an engine that frees only when a room ends.** Such a room grows while the player stays.
A tour of The Neverhood took 9.8 MB at the most, and 100 s in one room 12.1. Take the bound from the sources: all that the
classes of a room name, unpacked, for the largest room, and the rest: 25.7 MB, which leaves about 5. The badge had
18.1 MB free at the lowest, by script. A demo can hide the worst load as well: that animation of 1.8 MB is a small one in the free
demo. Compare the largest entry that each really uses, also through entries that only point to another
(tanmatsu-scummvm NOTES.md, not published; PC only but for the 18.1).

**Count a cut as saved only when the badge shows it.** Read the free memory in the log before and after each cut, and
read what the log says that the setting did. Elite Force had `num_fbs = 1` in its table as 0.77 MB saved for seven builds,
while the log said at each start "drawing into a scratch buffer", which took the same room again (`display.md`, "PPA
traps"). With port kit 0.2.1 the lowest free PSRAM of three missions was 768,044 to 779,596 bytes higher than in the fifth
build (annejan/tanmatsu-eliteforce v0.1.0, NOTES.md, "Eighth build"; on the badge).

**Look for data that is held twice before you look for a smaller format.** There
each sprite had a record in its object, in the engine's list and in the sprite
store, and the largest object was in memory as stored and as decoded. With
those gone the same model says 101 of 139 (PC only).

**The screens between levels count too.** They can load everything while the finished
level is still in memory. In Descent 3 a briefing loaded the pictures of all its pages at
once, each twice, 9 MB: after small level 1 the badge had 2.0 MB free there, and by the PC's count level 8
missed 4.5 MB. No flight, save or load by script had shown it. End every level by the
state that its own script sets, walk through the results and the briefing, and
write down the lowest free memory at each screen. Loading a page's pictures when it is
shown left 3.9 MB or more at the end of each of the 17 levels by that count. On the badge level 8 then
left 4.7 MB at the results and 5.7 at the pages; the least of the run, 3.9, was while its
saved game loaded (annejan/tanmatsu-descent3 551e816, patch 0053, NOTES.md;
the 17 levels PC only).

### A vector that grows needs both sizes at once

The old block and the new one are there together, and the new one is in one
piece. RollerCoaster Tycoon 2's list of sprites asked for 1.6 MB with 1.9 MB
free in pieces, and the park did not load. For a table that only grows and is
read by index, use pieces of a fixed size that never move: the load then got
past that point (annejan/tanmatsu-rct 2a7b18a, `ImageListElements`; on
the badge; the park still did not fit as a whole). Find such requests on the PC
with gdb: `break malloc if $rdi >= 700000`, then `bt`. The sizes differ with
the pointer width, the places do not. The same breakpoint on Quake III's wrapped `malloc()`
showed that 3.1 MB of a map were a film on a wall (tanmatsu-quake3 b5a3ebe,
NOTES.md, not published; PC only).

### A heap limit on the PC must have holes

From Team Arena on the Quake III port (tanmatsu-quake3 b5a3ebe, branch
`team-arena`, not published; all PC only, no badge run yet):

From Team Arena on the Quake III port (tanmatsu-quake3 b5a3ebe, branch
`team-arena`, not published; PC only where nothing else is said):

- **Such a model finds faults. It does not prove that a map fits.** mpteam2 played on
  the PC with `tlsf.c` and 250 to 500 KB less heap than planned, and on the badge its
  match ended with `Hunk_Alloc failed on 151488` soon after the load (5c82e22, NOTES.md,
  2026-12-28; on the badge). Write "fits on the PC". Let the code
  that gives up log the free bytes, the largest block and what it had already freed, or
  the slot tells you only that it failed.
- **The model had left the small blocks out, and they were the cause.** Blocks up to
  `CONFIG_SPIRAM_MALLOC_ALWAYSINTERNAL` go to internal RAM only while there is some left beside the
  reserve. After that they go to PSRAM: a record of
  a texture lay behind each texture, could not move, and kept the freed memory in
  pieces. With the small blocks in the heap the PC build failed with the badge's own message;
  with the records in one block, 128 at a time, three maps played on the badge (991117d,
  `softgl.c`; on the badge). Put small records that live long in a pool.
- **Counting the bytes is too kind.** 7 of 9 maps that fitted by the count failed when
  the same limit was one block managed by ESP-IDF's own `tlsf.c`, which builds on a
  PC as it is (`host/badge/main.c`, `HEAP_TLSF`). Count the small blocks in it too, unless
  the badge's log shows room in internal RAM for all of them (`SMALL_KB`).
- **Fit the model to one badge run, trust its free bytes, and put a stranger into it.** Return to Castle
  Wolfenstein's 32-bit PC build takes all blocks of the port's own code from `tlsf.c`, in the badge's order, in a piece
  of memory chosen so that two levels showed the badge's free bytes (within 4 KB and 0.1 MB). It then stopped at the
  third level, as the badge had, where a count of bytes had said that all levels fit, and a map of who owns the blocks
  between the holes named the engine's small ones (`RT_HEAP_MAP`). With those repaired it was too kind: 10.7 MB in one
  piece after a level, 2.8 on the badge, whose heap also serves the drivers, the C library and the tasks. With
  somebody who takes 40 bytes at each twelfth request and keeps them, the model stopped in the badge's level again.
  Since the engine has one heap of its own, the model is that heap, and says 950 KB at the lowest where the badge had
  936. The whole game then ran over it in one go on the PC: 32 levels with a fight in each, 26 saved games made and
  loaded, and a table of what is left in each level (annejan/tanmatsu-rtcw v0.1.0, `RT_HEAP` and `RT_STRANGER` in
  `host/heap.c`, `host/scripts/whole-game.py`, NOTES.md; compared with badge runs).
- **What fails is the large block for a moment, not the total**: a player's model (up to 1
  MB in one block), a TGA file (1 MB, and as much again as RGBA), a sound (three
  times its file). Read them in parts (patches 0102, 0107, 0108).
- **Make room when a block does not fit, not by a budget in advance.** Halve the
  largest texture until the block fits; leave the letters out, or nobody can
  read them (`softgl.c`, `sgl_make_room()`).
- **Blocks that only one module points to can move.** Moving the textures to lower
  addresses joins the holes that halving leaves. Keep a new block that lies higher
  than the old one until the end, or the heap gives the same one again
  (`compact()`).

### Look for large frames on the stack

Small log and path helpers with a 4 KB buffer each took 8 KB of stack in Jazz
Jackrabbit 2. Find them in the disassembly: `lui t0` before `add sp,sp,t0`
(annejan/tanmatsu-jazz2 cc462a2, NOTES.md).

The compiler gives the same list: build with `-fstack-usage` and sort the `.su` files on their second column. Six
functions of Magic Carpet took 150 to 227 KB each, a whole world as a local variable, on a stack of 256 KB. One of them is
a debugging call at the start of each level that does nothing: the frame is taken at the entry, before the `if` around
the local. 33 KB were left on the badge in every level of the second game, 232 KB after these six took their memory from
the heap (`patches/0015-large-frames.patch`; `tools/check-frames.sh` lets the build refuse a frame over 128 KB). The
heartbeat had printed the 33 KB in each run by script, and nobody looked until it stood in the log of a session by hand:
read the least stack of every run (annejan/tanmatsu-magiccarpet v0.1.0, NOTES.md, "The stack"; on the badge).

Try the stack on the PC too: a 32-bit build under `ulimit -s 128` plays or dies. Print the address of a frame at each mark
of the script: a menu that opens a game that opens a menu shows as a depth that grows (the same,
`components/magiccarpet/port/mc_measure.cpp`, `host/scripts/m2menuload.txt`; PC only).

### Cutting an engine that holds everything

**Count the heap by the place that asks before you choose what to shrink.** In Aliens versus Predator 16-bit sounds were
the largest part, 8.1 of 30 MB, and not the textures; they became 4-bit. What else helped there: keep the pieces that a level has
twice only once, with a hash and a compare while it loads (2.7 of 24.8 MB in the largest level; only for data that nobody
changes later), and keep the table of an archive in memory in place of the whole archive, with the last one open (the peak
of a load from 24.3 to 22.2 MB) (annejan/tanmatsu-avp v0.1.0 `host/heap.c`, `PoolShare()` and `ffread.cpp` in `patches/engine.patch`; PC only).

**An engine with a resource cache can fit by a limit on one kind.** POSTAL's levels needed up to 47.7 MB, with 7 to 32 MB of
sounds. With 6 MB for the sounds, and the one that was not used for the longest time released first, every level stays under 23.2 MB. A question
such as "is this sound playing?" went through the cache and loaded the sound: give it a lookup that does not load
(annejan/tanmatsu-postal v0.1.0 `components/postal/patch_postal.py`, `PurgeOldest()` and `Peek()`; PC only).

**A cache that never evicts needs a tour through all levels in one run**, not the peak of each level: 2,819 KB against 2,681
in Alone in the Dark (annejan/tanmatsu-aitd v0.1.0, `host/scripts/tour.txt`, NOTES.md; PC only).

Descent 3 went from 79 to 17.6 MB in level 1 with these, all on the PC
(annejan/tanmatsu-descent3 1de3c16, one commit a cut in `patches/`, the gain of each
in `results/cuts.tsv`). The check for each cut is in
`diagnostics.md`, "To see whether a memory cut loses anything".

- **A table with the maximum of the campaign needs pages, not a smaller
  maximum.** `PagedTable<T,N>` keeps `table[i]` in the code and allocates a
  page of entries at the first touch (`lib/pagedtable.h`). A loop over all
  entries must ask `has(i)` first, or it allocates everything.
- **A guessed lower maximum breaks quietly.** 512 sound objects in place of
  3,000 refused 1,775 sounds, and only the log said so.
- **After you make a table shorter, search for every loop to the old constant, and run a save, a load, a restart and a
  change of level under the address sanitizer.** Return to Castle Wolfenstein's records per soldier went from a fixed number
  to what the map needs. Loops to `MAX_CLIENTS` were left in the saving and in the client's restart, and all ran without a
  crash. Change the number itself only when the last level is shut down: its game still goes over the old count
  (annejan/tanmatsu-rtcw v0.1.0, `game/g_save.c`, `cgame/cg_servercmds.c`, `sv_heldClients` in
  `server/sv_init.c`, all in `patches/engine.patch`;
  the faults on the PC only).
- **One kind of store serves textures, lightmaps, samples and models**: read on first
  use, and drop the least recently used, only between frames. What the last
  frame used stays, so a pointer is safe within its frame. Give data that the
  game may write into a hash: a changed block cannot be read again and must
  stay (`bitmap/lightmap.cpp`, `lm_StoreFrame()`).
  Prove such a store on the PC in two steps: compare every item with the
  original reader, then play the same tour with a budget ten times too small.
  Ultima VIII's engine reads single shape frames that way now: all 87,627 frames
  of three games were equal to upstream's, and with 512 KB in place of 5 MB a
  tour of ten maps showed the same rooms. The heap at its end was 19.0 MB, was
  28.8 (tanmatsu-scummvm c8293c0, `port/ultima8_shapes.inc`,
  NOTES.md (not published); the proof on the PC. On the badge the first levels of both Crusader
  games ran with it, with at least 14.6 MB of PSRAM free).
- **Keep the small lists and drop the geometry.** The AI asks each robot for
  its guns every frame, which brought every model back every frame
  (`model/polymodel.cpp`, `FreePolymodelParts()`).
- **Search for every `&table[i]` when data is paged**, also in the module that
  owns the table: each is a pointer to data that may be gone. Crashes of this
  kind passed the check on three levels and showed on others, so run them all
  (`tools/all.sh`).
- **Lists computed for all rooms at once need work memory for all rooms at
  once.** One room at a time took the peak at a level change from 118.5 to
  101.5 MB, with the same result.
- **Round what is stored, not what is derived from it.** Sort order,
  room centres and path points made from bounding boxes in 16 bits changed the
  game until they came from the exact vertices again (`Descent3/BOA.cpp`,
  `ComputeFaceBoxes()`). The boxes themselves, rounded outwards, can still give
  a test one face more: the state differed in 246 of 2,176 frames, all in one
  level, and no picture there did.

From two other scouts (annejan/tanmatsu-forsaken 9032019, annejan/tanmatsu-eliteforce v0.1.0, NOTES.md; PC only):

- **Single player may load all that multiplayer needs.** Forsaken loads 160 models of bikers, 150 of
  them of bikers that the player does not ride. Look for the function that already switches models off by game
  mode, and check who else uses one before you leave it out: some enemies borrow them.
- **Skeletal poses can stay on the card.** In Elite Force (id Tech 3 with MDR models) they were about 95 % of
  the model memory, 8 to 38 MB a mission. The bones stay packed in a file, with a cache of 0.5 to 1 MB in
  pages of 8 KB and a ring of 4 unpacked frames: 6,000 pictures of one mission read 121 pages with 1 MB, 49 at most in one
  picture, at the start (`tr_pose.c`). The card's time is not measured.
- **Halved textures in 4 bits a texel take the memory of quartered ones in 16 bits, and look better**
  (34.8 against 30.9 dB): 3.0 to 3.8 MB a mission where it was 6.4 to 7.8. Blocks of 4x4 as in BC1, unpacked
  a whole level at a time into a store of 640 KB, so the drawing loops do not change. Cut the source colours to 16
  bits before packing, or near black turns grey in passes that add light (annejan/tanmatsu-eliteforce v0.1.0,
  `components/softgl/pack4.c`).
  **A store that is too small gives no error**: a level of a texture that finds no room is drawn from the next smaller
  one, so textures get blurry and thin ones vanish. In Return to Castle Wolfenstein 640 KB lost a wire fence and barbed
  wire, and 1024 KB kept them. Print the count of levels without room (`sgl_stats.no_room`), and compare the pictures once
  on the PC with a much larger store (`STORE_KB` in `host/plat_host.c`; annejan/tanmatsu-rtcw v0.1.0, `sgl_level()` in
  `components/softgl/softgl.c`; PC only).
- **Tables that only the menu needs can leave memory in play** when the menu is a module of its own: 1.4 MB there.
  On the badge it must then be a file that the app loads.
- **A cut that throws data away after the load raises the peak: throw it away while reading.** Return to Castle
  Wolfenstein's soldiers need only the faces at ladders from the file of their ways, 3 to 4.3 MB less a level. The
  port first read the whole file and then ran id's own `AAS_Optimize()`, which copies what stays: 3.9 and 3.1 MB at
  once, and the badge crashed there at the third level. Now it reads through a window of 16 KB and keeps only those
  faces, with the same counts and sums for all 39 files (annejan/tanmatsu-rtcw v0.1.0, `AAS_LoadLadders()` in
  `patches/engine.patch`; the comparison on the PC, the crash and the repair on the badge).

### Textures and sounds as they lie in memory

A PC build with the port's own drawing code and 32-bit structures can load a level and write out what
it has in memory. The badge then reads it without unpacking. Elite Force's first level started in 0.4 s
instead of 1.7 s on the PC, and the block of 3 to 7 MB for unpacking a long sound was gone; of a sound
only the length is needed at the start, the rest is read when it first plays (annejan/tanmatsu-eliteforce v0.1.0,
`tools/pack.py`, `client/snd_mem.c` in `patches/engine.patch`; the times on the PC). On the badge the same level still
took 21 s, and 13.5 s after the loading screen was drawn three times a second only and a checksum over the
whole file was gone (same source, NOTES.md; the log with the 13.5 s is not published).
One block for all pixels of a sprite file, with pointers into it, took 15,000 allocations and a second copy out of Dune
2000's load. Two traps of C++ there: `v = {}` on a `std::vector` empties it and keeps its memory, so swap it with a new one; and
a file stream has a buffer of `BUFSIZ`, 128 bytes in the badge's libstdc++, so give it 32 KB with `pubsetbuf()` before `open()`
(annejan/tanmatsu-dune2000 v0.1.0, `0001-tanmatsu.patch`, `0003-badge.patch`; PC only, the 128 read in the built app).

Return to Castle Wolfenstein took 85 s to load its first level, and only 11 s of that was the card: the rest was decoding
pictures, packing them to 4 bits, and work done twice. Now a tool on the PC writes every picture at the size, in the bits and
with the gamma that the badge draws, and the same level loads in 16 s. Part of the gain is from other repairs of that build,
such as not reading the paks' directories again. So take the card's share of a slow load first: when it is small, move the
work to the PC (annejan/tanmatsu-rtcw v0.1.0, `tools/convert.py`, `R_UploadReady()` in `patches/engine.patch`; the
times on the badge).

**A long step at a load that is not the card can be a table over all pairs of places**: the enemies' ways,
or what is seen from where, made by the engine at each load. Forsaken's search walked every way: 6.3 to 10.6 s
on the badge for 225 to 246 places, 0.14 to 0.22 s on the PC, so the PC's time warns of nothing. Dijkstra from each
place took 0.05 s on the badge and gave the same table bit for bit in all 32 missions; loads of a save went
from 13.0 to 2.5 s (annejan/tanmatsu-forsaken 118628b, `patches/engine.patch`, `node.c`; on the badge). Keep the
old function behind a build switch and compare the whole tables, on the PC for all levels and once on the badge.

**Compare internal memory with the last build that ran on the badge**, not with the last commit. Always-inline
code had added 21 KB over several commits of Masagin, and no single one showed it (annejan/tanmatsu-masagin NOTES.md
"Builds", d80a1e8; on the badge).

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
and 21.8 KB in `SaveGame` (RV32, -O2). A C++ engine can keep its whole world there: Dune 2000 had three objects of
together 0.5 MB as locals of `main()`, which no count of the heap shows (annejan/tanmatsu-dune2000 v0.1.0, `0001-tanmatsu.patch`; PC only). A renderer that puts an array for each
frame on the stack (a span list, a column buffer) uses that stack at every
frame. Move such an array to a `static` buffer, and put it in internal RAM
or PSRAM by the order above. Then log the game stack's low-water mark.

### Initialised data in PSRAM

ESP-IDF puts no initialised data in PSRAM (`EXT_RAM_BSS_ATTR` and
`.ext_ram_noinit` hold zeroes or nothing). A build can do it, for big
tables that fill internal RAM: tanmatsu-dethrace `tools/dr_ext_data.py`
(5057967; host and link tested, not yet run on the badge). The parts: a
generated assembly file with a hole in `.flash.rodata` and a room in
`.ext_ram_noinit`; a linker script after `sections.ld` that links the data
at the room; a post-link step that copies the bytes into the hole and makes
the section NOBITS; a constructor that copies hole to room at start. Four
traps: `INSERT` breaks the link with `--enable-non-contiguous-regions`
(the TLS sections are no longer adjacent); `--gc-sections` drops the room
unless code names it; the bootloader maps one DROM segment, so the hole
must be inside `.flash.rodata`; `.sdata` stays internal (`gp`).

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

- **No card reader: make the badge a USB disk.** The app repository's "USB
  disk drive" app (`nl.nicolaielectronics.usbmsc`) shows the card to the PC
  as mass storage, at 440 to 675 KB/s: 517 MB took about 13 minutes, where
  the badge link would take hours (tanmatsu-devilutionx session). A person must press F1 on the
  badge to leave it (`tanmatsu` skill, "Large files go by size"). Write with
  direct I/O (`dd oflag=direct`, or `cp` then `sync` per file) and read back
  with `iflag=direct`: a buffered `rsync` ran 200 MB ahead of the device,
  and the tail was lost when the disk went away.
- After a copy to a mounted card: `sync`, compare the files with `cmp`, and
  ask the human to eject the volume. Compare against the card, not the page
  cache: `dd iflag=direct if=<file> | sha256sum` (tanmatsu-scummvm session).
  A copy that `sync` finished can still differ: 1 of 8578 files (3.5 GB by
  `rsync`) read back wrong, and a second copy fixed it (tanmatsu-scummvm
  session, 2026-12-09). So compare by checksum after you unmount the card and
  mount it again, never by size only: ten files on the owner's card had the
  right size and wrong bits, mostly one flipped bit in each wrong byte (2026-12-27).
  **Two equal reads prove nothing; only a read that equals the original does, after a new
  mount.** One USB reader (14cd:125c, `max_sectors_kb` 120) gave wrong data in transfers of
  120 KB, and the same wrong data again for a while. Direct reads of 64 KB or less were right every
  time: a bad piece of 120 KB in a 144 MB file 6 times out of 6, then 1.09 GB. So when a piece of about
  120 KB differs, read it again with `dd iflag=direct bs=64k` before you blame the card
  (measured on the owner's laptop, 2026-12-29). Before any repair, mount the card
  read-only. Make the list of checksums in plain `sha256sum` format, with
  paths from the card's root: `sha256sum -c` then reads the card back after the new
  mount.
  Another reader, USB 3 (Genesys Logic 05e3:0749), wrote 2,137 files, 3.7 GB, at about 10 MB/s, and all were right on
  reading back (2026-12-30). A second copy of a large game folder on the PC costs no room on btrfs with `cp --reflink=always`.
- Plugins and other files the app needs to start also go by card reader.
  ScummVM's uploads of 18 plugin files over the badge link timed out at
  times, and once the app started before every plugin was there: the
  missing engines were silently absent (tanmatsu-scummvm session). After an upload over the badge link:
  check the file sizes on the card.
- Compare the folder on the badge with the source after a card session too.
  One of Wing Commander's 85 files was missing, although the copy had been
  compared on the laptop. A script that asks for names and sizes over the
  badge link is enough; the launcher has no CRC for files on the card
  (annejan/tanmatsu-wc1 7b1786c, `tools/compare_tree.py`; on the badge).
  For the contents, let a debug build log the CRC-32 of each file when the test script asks for it
  (annejan/tanmatsu-powerslave 6fdfb57, `log_checksums()` in `ps_autorun.cpp`; on the badge).
- **A later version can bring its new files in a second small archive that is read first**, in place of the whole one again.
  Outlaws gave the same results and sound from the two as from the original archives, in 16 levels
  (annejan/tanmatsu-outlaws 5540e06, `tools/pack.py --without`, `ol_files.cpp`, NOTES.md; PC only).
- **A big upload over the badge link needs longer time-outs.** 11.5 MB
  timed out at 63% with the default chunk time-out of 0.5 s;
  `--chunk-timeout 5 --xfer-timeout 30` finished it in under 6 minutes
  (annejan/tanmatsu-sc2 NOTES.md, first install, 2026-12-19; the defaults are
  in `badgelink.py`: 0.5 and 10; on the badge).
- Game data never goes in the repository or the app package. `release.md`
  has the README rules. The one exception is freeware data whose licence
  allows it: the app repository package can bring it along as assets.
  Supaplex does this with 117 files, 8.8 MB, and `external_only`
  (tanmatsu-supaplex: tools/bundle.py, be569d4). The metadata is in the
  base `tanmatsu` skill.

For a first test, make a small pack: log every file the engine opens on
the PC, and every file it only asks for by name (a check that a file exists
loads nothing, but a set picture left out for that reason crashed the PC
build later). Write the archives again with only those files, and run the
PC build on the pack before the badge does: 41 MB in place of 1.3 GB
(annejan/tanmatsu-grim `tools/testpack.py`; PC only).

### For a test, only the files that a run reads

Record on the PC which files a run opens and pack only those: five files and
1.6 MB in place of 38 MB, 25 s over badgelink (annejan/tanmatsu-jazz2 cc462a2,
`SLOT.md`; on the badge). For archives, record how far each file
is read, cut it after that byte and fill what is not needed with zeroes:
Descent 3's 194 to 203 MB became 65 MB, 18.2 MB packed (annejan/tanmatsu-descent3
ff11507, `tools/cardfolder.py`, `tools/slot.sh`; PC only). Compare the
warnings of a run on the cut folder with those of a run on the whole data, not
only the errors: two of its sound streams had lost their last bytes, where the
header is, and the game tried to open them again in 78 of 429 frames, 110 ms
each time (d041801, NOTES.md; on the badge).
An archive with a map can be written anew: Gabriel Knight 2 has 3.3 GB, and 37 MB held what an `strace` had seen, with the
heaviest films in the place of the first ones. ScummVM knows no such version of the game, so the test build has to turn its
fallback detection on (annejan/tanmatsu-scummvm v0.9.2, NOTES.md; on the badge).
Trace the very script that will play the small set: another way through the game, such as Esc on a film, loads other files
(Phantasmagoria; tanmatsu-scummvm b172518, NOTES.md, not published; on the badge).

**A reduced data set hides a file that the README forgets.** Before a release,
start the app once with exactly the files that the README tells a player to
copy. Grim Fandango's README called `commentary.lab` not needed; the engine
stops at its start without it. The test pack held the file, so every test
passed, and the owner's card, filled by the README, showed only "stopped with
an error" (annejan/tanmatsu-grim e2980c6). On the badge.
Let a script make that folder from the README's own list, with an empty user
folder: in annejan/tanmatsu-rct it also found a wrong file count and a folder that the
README did not name (2a7b18a, `tools/host/readme-files-test.sh`;
PC only).

## Sounds that are all read at level start (EDuke32 family)

Rednukem reads every sound at each level, and a sound with `snd.ptr == NULL`
is "invalid". With a small cache, load it in `S_PlaySound()` and
`S_PlaySound3D()` instead, and set its lock to 199 after the load so that it
can leave the cache again (NBlood af094bfa `source/rr/src/sounds.cpp`;
annejan/tanmatsu-rr 1e1ad88: `components/rednukem/patches.cmake`; not yet run on the
badge).

## Many small files: keep them in memory

- **Read only:** after the start, a background task reads them whole into
  PSRAM, and `open()` answers from there; a file that is not there yet comes
  from the card as before. In Abuse 223 files, 11.6 MB, took 13 to 14.5 s
  beside the game, and the longest frame in play went from 967 to 22 ms (89 at
  a level load). In the engine only the names of four calls change
  (annejan/tanmatsu-abuse cd658d3, `components/abuse/port/ab_files.cpp`,
  NOTES.md, "Second badge slot"; on the badge).
- **Written too:** an engine that keeps its running game as some 200 files wants
  them in memory, and one file on the card. Exult then opens about 13 files for
  a save and a load in place of 460: a save took 1.3 s, not 15, and a load 1.6
  s, not 31 (annejan/tanmatsu-ultima7 99d12c4,
  `components/exult/port/u7_files.cc`; b5c0903, NOTES.md; on the badge).
- **Both make the start longer when they read beside it**, because there is one
  card. 2 MB more cost Exult's start 3 s, and took the lowest free PSRAM from
  8.0 to 6.3 MB (annejan/tanmatsu-ultima7 ba9ab46, NOTES.md, "Third badge
  slot"; on the badge).

- **A small archive opened for every entry:** count and time the `fopen()` calls of a
  slow load before you look at the reads. Little Big Adventure opens its archives of under 1 MB
  twice for each entry, 18 to 27 ms each time: about 2200 opens were 41 of the 82 s of
  its two long loads. The port keeps a handle that is opened twice in a row, under
  the wrapped `fopen()` and `fclose()`, and closes it at any write. The loads went from 38.4 and
  43.1 s to 8.7 and 14.1 s. A rule by size (1 MB and more) had hidden these files; use
  the repetition as the rule (tanmatsu-scummvm c05fc91,
  `components/scummvm/port/dircache.c`, `kept_add()`; on the badge).
- **Hundreds of loose files at a mission's start: one pack file.** Two missions of Forsaken opened 940 files, 528 of them
  not for the first time, and read 13.5 MB in small pieces (counted on the PC). One pack with one open, a sorted table of
  name hashes, every file at a multiple of 512 bytes, whole files read with `read()` into memory aligned to 128
  bytes, and the 16 last used small files kept: from 18.2 to 1.4 s and from 36.3 to 5.1 s
  (annejan/tanmatsu-forsaken 9897dfb, `f_pack.c`, `tools/mkpack.py`; on the badge).

## Saves and second loads need memory too

From RollerCoaster Tycoon 2 (annejan/tanmatsu-rct 6b517b8; on the badge):

- **A cache must give its memory back for a save or a load.** Every autosave
  failed in a busy park until the sprite cache was released during the save;
  then a save took 3.1 s, with 1.65 MB free at the lowest. It must also take
  a smaller block when the heap is in pieces, not end the game.
- **A second load in one run is another test than the first.** A park loads
  in 5.5 MB at the start, and fails with 9.7 MB free from inside a park: the
  old state is still there and the heap is in pieces. Test "open another
  game" before you promise a menu; restarting the engine is the other way.
- **Open another level by a restart of the app when it does not fit beside
  the running one.** `esp_restart()` keeps the launcher's choice of app in
  RTC memory, so the same app comes back. Save, write the choice to a file,
  stop the sound, restart. Remove or rename the file before the load, so
  that a file that cannot load is tried once and makes no restart loop. For
  a file that does not exist, do not restart: show the error. The new park
  is on the panel 24 to 27 s after the restart (`RctSwitchPark()` and
  `startPark()` in `port/plugin/rct_engine.cpp`, adb7be8).
- **Give the stores of paged data what a level leaves over**, at its first
  frame, and shrink them before a level or a saved game is loaded, which is the
  peak. Rank the stores by time saved for each MB: in Descent 3 models and sounds
  came first, not textures. The tour of level 8 then read 23 MB in place of
  58 (PC count), and its card time went from 14.9 to 5.5 ms a frame on the badge.
  Count buffers that come later: the drawing test took free memory below the 4 MB
  that was meant to stay (annejan/tanmatsu-descent3 ea6960b, c124ebc,
  `d3_share_memory()`).
- A decoder that writes its first step to a worst-case buffer can often do
  both steps in one pass: an iterator over the run-length step removed a
  2.56 MB block (`RleBytes` in `patch_engine.py`).

A 32-bit PC heap figure is an upper bound: the badge used 19.15 MB where
the PC counted 22.24 for the same scene. glibc's smallest chunk is 16 bytes,
and blocks under 128 bytes can go to internal RAM on the badge (annejan/tanmatsu-grim d7ae643; on the badge).

**Free memory falls by the same amount at each load:** look for `release()` on a
`std::unique_ptr` whose result nobody uses. It drops the pointer and deletes nothing;
`reset()` was meant. Commander Genius kept 256 KB for each loaded game (a finished
cross-fade, `GsKit/base/video/GsEffectController.h:39`) and 300 to 350 KB for each look at the status
screen (`vorticon/ai/CPlayerLevel.cpp:1021`). To find such a leak, list the live heap blocks per
call stack on the PC at the third and at the thirteenth round, and subtract. After the repair, run
AddressSanitizer: something may still use the object that is now deleted (tanmatsu-keen 3baa875 and
6e825e2, `tools/release-test.sh`; on the badge: 11 loads in Keen 3 took 22 KB in all after the repair).
Forsaken's missions each looked fine alone, at 19 to 29 MB; after 32 in a row the heap was 125 MB. One `free()` was
missing in each of three loaders, 3.4 MB a level. So print the heap at each level's start in a walk through the whole
campaign (annejan/tanmatsu-forsaken 9032019, `originalVerts` in `patches/engine.patch`, `HOST_CAMPAIGN`; PC only).

## fwrite() fills the buffer, then fputc(): one byte behind it

picolibc's `fwrite()` can fill a file's buffer to its last byte with small
writes and leave it full. The next byte-wise put on the same `FILE` (`fputc()`,
`fputs()`, `fprintf()`) then writes one byte behind the buffer, into the head
of the next heap block, and a later `malloc()` crashes. A file that is
written with `fwrite()` alone is safe. One with only `fputs()` and `fprintf()` in the
source is not always: gcc turns a literal text in them into `fwrite()`.

- **Which versions:** 1.8.10 (toolchain esp-15.2.0_20251204, ESP-IDF 6.0.2) and
  1.8.11 (esp-15.3.0_20261030) have it. It is picolibc issue 1374, repaired in
  `fwrite()` by pull request 1375 (merged 2026-08-22), and no release up to
  1.8.12 has the repair.
- **How often:** only when the lengths add up to the buffer's size just before a put. The
  buffer is allocated at the first read or write, with `st_blksize` from `fstat()`, or 128
  bytes when that is 0. On FAT it is `CONFIG_FATFS_VFS_FSTAT_BLKSIZE`
  (`vfs_fat.c:680`, ESP-IDF 6.0.2): 0 by default, 8192 in most ports here.
  A small buffer fills up exactly more often, but 8192 does not prevent it: Descent 3
  has 8192, and its saves crashed in two of four levels, the same two each time.
  A file from `funopen()` always has 128 bytes, and they lie at the end of the FILE's own block:
  the byte behind them is the head of the next heap block. An own file layer over `funopen()`
  needs the repair at link time (annejan/tanmatsu-forsaken 4ba67e5, `components/forsaken/port/f_pack.c`,
  `components/picolibc_put_fix/`; read in the app's ELF, no crash seen).
- **Repair in the source:** use only `fwrite()` on a file that gets both. Descent
  3's file layer does (annejan/tanmatsu-descent3 2bdb455, `cf_WriteByte()` in
  `cfile/cfile.cpp`; the crash on the badge, the
  repair not yet). Its `tools/rv/putc.sh` shows the fault without the game, in a
  simulator (`diagnostics.md`, "The badge's own object files in a simulator").
- **Repair at link time**, for an engine with many such places: a function in the place of
  `__bufio_put()` that empties a full buffer before the byte goes in. From port kit 4f01f36 on it is
  the component `tpk_picolibc_fix`: set `CONFIG_TPK_PICOLIBC_FIX=y` (off by default) and run `make
  reconfigure`. Switch it on when the engine writes its own saves, unless you have read that no file is
  written both ways. Take out an own copy first, or the linker finds the function twice. A port with an
  older pin, or without the kit, copies the component: one C file and the two link options in its
  `CMakeLists.txt`, for picolibc only. It works when `fdopen()` in the ELF's disassembly names
  `__wrap___bufio_put`. In a simulator, with the toolchain's own `libc.a`,
  2,261 files of mixed writes gave heap errors without it and none with it,
  and the files were equal to the PC's. On the badge, in Commander Keen 3: 132
  saves inside a level, every file right and every heap check clean. A counter in
  the wrapper says whether a run met the fault at all: 12 full buffers, in 11 of
  the saves (tanmatsu-keen 361935d; test branch `savetest` 7aa7924, not published). In a GraceLoader app it does nothing: the
  loader makes the `FILE`, so the repair belongs in the loader (not tried).
- **Which files can hit it:** one that is smaller than the buffer never can, so
  the settings files of most ports are safe with 8192. Of the released ports read
  for it, Commander Keen is the one a player meets: tinyxml2's printer writes text with
  `fwrite()` and brackets with `fputc()`, about 8 in 100 saves inside a level of
  Keen 1 to 3 (a model with the real writer, and 11 in 132 on the badge). Hexen's map files have
  about 1 in 8000, and OpenDUNE needs 65 units in a save.
- **`fclose()` returns 0 when its last flush fails** on a full card (the same test).
  Check `fflush()` and `ferror()` before it when you write a save.

## File names in DOS add-ons

- An add-on that a DOS launcher starts may be only a set of file renames:
  `strings` on the launcher gives the pairs (six files for Redneck
  Rampage's Route 66). Do the swap in the file layer; do not ask the player
  to rename files (annejan/tanmatsu-rr 3c36a86: `swap_name()` in `port/rn_files.c`; PC only).
- Build's `Bcorrectfilename()` turns a backslash into a slash on Windows
  only, and scripts write `Route66\Start.map`. Every Build port that takes
  map names from a script needs the conversion (NBlood af094bfa
  `source/build/src/compat.cpp:196`; PC only).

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
| A file writes, then `fclose` fails with EIO, or reads of one file fail | FatFs's per-file buffer (512 bytes) landed in SPM or LP RAM, where SD DMA cannot reach | `SPIRAM_MALLOC_ALWAYSINTERNAL` below 512 (Shadow Warrior uses 128), or hold all free SPM and LP RAM during `fopen` (annejan/tanmatsu-portals-grace: main/card.c, 6d4ef37) |
| Saves stop working after about 25 minutes | a `FILE*` leaked on every save until the mount's open-file places (5 there) were gone | close every path (Irak4t0n/HowBoyMatsu `DEVLOG.md:218-222`) |
| A scan of hundreds of files takes tens of seconds | each `stat()` searches the folder again, 7 to 15 ms | `stat()` each file straight after `readdir()` returns it: ESP-IDF answers that one from what `readdir()` read (adafruit/Adafruit_Retro_Metro 49e9e2d: 21.5 s to 0.3 s) |
| A sequential read is slow although it uses stdio | the engine seeks to where it already is, and the C library's `fseek` drops the read buffer | skip a seek to the current position (Octo-o-o-o/m5stack_tab5_jinyong `docs/HANDHELD_PORT_PLAYBOOK.md:393-398`: 4 MB had become about 2500 reads) |
| A USB stick never mounts: `msc_host_vfs_register failed: ESP_ERR_NOT_FOUND` | FatFs has 2 volumes by default, and `/int` and the SD card take both | `CONFIG_FATFS_VOLUME_COUNT=3` (badgeteam/tanmatsu-c64 `CLAUDE.md:108-123`, 5ef8625) |
| The link fails: internal RAM overflows | the engine's `.bss` is not in PSRAM | linker fragment with its own scheme (tanmatsu-redalert 7c39908) |
| "Out of memory" at new game; PSRAM falls in the heartbeat | an upstream buffer sized for a PC | wrap it away or cap it (tanmatsu-redalert 41e2718) |
| `Store access fault`, MTVAL 0, in `memcpy` when a movie starts | load a whole file, then copy it; malloc gave NULL | read straight into the final buffer (tanmatsu-shockolate 89cff77) |
| The log is flooded with failed allocations at start | the engine probes for memory | limit the logger to 5 lines a second |
| A PC engine needs more than the free PSRAM: OpenXcom's UFO took 38.5 MiB in the menu, 46.2 on the globe, 44 to 47 in battle (measured natively, 32-bit) | its mixer keeps sounds at 22 kHz 16-bit stereo (11.7 MB), the globe has a surface cache, the font has every script, autosave makes a spike | own `Mix_*` that keeps the u8 11025 Hz mono chunks; `-globeSurfaceCache false` (-7.4 MB); a Latin-only `Font.dat` (-7.3 MB); `-autosave false` (a spike of 3.6 to 6.7 MB): under 28 MB (tanmatsu-xcom NOTES.md, "Lessons for the skill", a8f67af; measured natively). Trim the font in a build step, not by asking players to edit `Font.dat`: `tools/mkfont.py` in `make assets` drops the Japanese, Korean and Chinese sheets, 7.5 MB of PSRAM that Terror from the Deep needs (cdd3795; on the badge) |
| An SDL 1.2 engine with thousands of 8-bit sprite surfaces runs out of PSRAM: OpenXcom's TFTD fell to 0.86 MB free while loading fonts | the shim gave every 8-bit surface its own 256-colour palette, 1 KB each | intern the palettes: a refcounted table keyed by an FNV hash; `SDL_SetColors` on a shared one builds the new colours on the stack and swaps. Keep the screen and image-loaded surfaces private, since the game writes colour 255 into them. About 6 MB saved in TFTD, about 7 MB free at the same point (tanmatsu-xcom `components/openxcom/port/sdl12_video.c`, `palette_find()`, `palette_release()`, f8f1619; NOTES.md, builds 5 and 6, 6ca9ded; on the badge) |
| Out of PSRAM while a game loads: Commander Keen 5 went from 25.5 MB free to 3.5 MB, then a NULL surface | Commander Genius renders every AdLib sound effect to PCM at load, in the mixer's format: at 44100 Hz stereo more than 13 MB (`GsKit/base/audio/CAudioResources.cpp:58-66`). Its Galaxy loader keeps 4 copies of every sprite (players 2 to 4, Hard and Expert enemy colours; `src/engine/keen/galaxy/res/CEGAGraphicsGalaxy.cpp:1741`), each an 8-bit surface with its own palette: graphics took 16.5 MB. Each legacy font is kept at 1x, 2x, 3x and 4x, 30 times the 1x surface: 4.6 MB (`GsKit/graphics/GsFontLegacy.cpp:30-45`, `:338-358`) | report a 22050 Hz mono mix format from `Mix_QuerySpec()`, which the engine adopts, and widen it in the fill function (a quarter of the memory; `audio.md`); keep only sprite set 0 and let an empty set fall back to it (3.8 MB saved); keep each font at 1x only, the scale `CVideoDriver::getOptimalScaling()` picks for a 320x200 picture (0.43 MB). Found with the free PSRAM on every engine log line (`diagnostics.md`) (tanmatsu-keen `components/commandergenius/port/sdl2_mixer.c:7-19`, `CMakeLists.txt:128-146` and `:158-170`, 9364174; NOTES.md builds 2 to 7; on the badge) |
| A new hero cannot be saved: "Unable to open archive" (DevilutionX 1.5.5) | `UNPACKED_SAVES` never makes the save folder | the default MPQ saves, which make their folder (tanmatsu-devilutionx: components/devilutionx/CMakeLists.txt:193-195, 4da65d2; NOTES.md builds 1 and 2; on the badge) |
| A buffer that must be internal is in PSRAM in the map file | `*` in the linker mapping moved the port's own statics | `(default)` entries (tanmatsu-descent 468a499) |
| An emulator core's `.bss` alone is near the size of PSRAM: DOSBox Pure's is 23.7 MB on RV32, 21.5 MB of it the `paging` object | the core hard-defines `USE_FULL_TLB` (`include/paging.h:32`) and stops the build with `#error Partial TLB not supported` without it (`src/cpu/paging.cpp:1574`, libretro/dosbox-pure e39497e): five arrays with one entry for each 4 KB page of the 4 GB address space, 20 MiB (`paging.h:166-170`) | a hashed, tagged, direct-mapped TLB of 64K slots (1.5 MiB) behind proxy objects, so `paging.tlb.read[page]` and the other uses, about 100 in upstream, compile unchanged; a page not in its slot reads as a page in the init state and is linked again on its next access. A host test gave the same frames and sound as the unchanged core for Keen 4, Wolf3D, Doom and Quake, also with 256 and 64 slots (tanmatsu-dosbox `components/dosbox/patch/dbp_tlb.h`, `hosttest/run_tests.sh`; NOTES.md, not published; not yet on the badge) |
| Internal heap much smaller than in a sibling port | large `.data` stays internal | data image in PSRAM (tanmatsu-shadowwarrior 11e5f4c) |
| A crash or a hang where the game task reads flash or NVS | the task's stack is in PSRAM | helper task with an internal stack (tanmatsu-redalert 56ab0b2) |
| An assert in `spi_flash_enable_interrupts_caches_and_other_cpu`, then an illegal instruction, when the game lists or reads files on `/int` | `/int` is internal flash: a read switches the cache off, and PSRAM with it, under a task whose stack is in PSRAM | `stat()`, list and read `/int` in a short task with its stack in internal RAM while the game task waits (tanmatsu-scummvm c52d5e8; on the badge) |
| A log or `stdout.txt` on the card is 0 bytes after a crash | FAT writes the file size at `fsync()` or close | `fsync()` every 2 s and before restart (tanmatsu-duke3d: port/duke_tanmatsu.c, `game_messages_sync()`) |
| A save is gone after the card was full. | The engine writes the save in place, or removes the old one before it knows that the write worked. | Write to a new name, call `fflush()` and look at its result and at `ferror()` before `fclose()`, then rename: picolibc's `fclose()` drops the error of its last flush, and a save of under 8 KB is written inside `fclose()`, so a full card gives an empty file and success. glibc reports it, so a PC test with `ulimit -f` and SIGXFSZ ignored shows only the in-place fault, not this one (two ports found it on one day by disassembly: annejan/tanmatsu-darkforces `FileStream::close`, 7ff00df; tanmatsu-pop `pop_patch(seg000)`, fdce3c8, not published). | annejan/tanmatsu-darkforces NOTES.md, ce94b14, `components/tfe/patch_tfe.py`; PC only |
| The engine crashes on an archive that opens. | A copy to the card stopped half way. | At the start, check the directory and the end of each entry against the file size, and name the file in the error. | annejan/tanmatsu-darkforces NOTES.md, ce94b14; PC only |
| A quickload takes seconds, and the card is not reading game data. | The engine checks again and again for a folder that is not there, at 15 to 20 ms each time on the card: SDLPoP asked 111 times in one quickload, 2.1 s. | Remember the answers of `stat()` in the port layer. `strace -e trace=file` on a host build lists the calls. A second case: an engine that looks for a loose file before its archive walked the card 409 times in one load; with a block cache and no search for loose files the load went from 46.8 to 14.9 s (annejan/tanmatsu-openkingdoms 69bd8ab and NOTES.md runs 3 and 4; on the badge, together with other changes). | tanmatsu-pop `components/sdlpop/port/pop_files.c`, `stat_remembered()`, 6008123, not published; on the badge |
| Game data must go to the card and AppFS is full. | The USB disk app cannot be started over badgelink either when it is only on the card and has no room in AppFS. | Then the data goes over badgelink: 66 MB took 14 minutes. Plan the claim for it, or free room in AppFS first (the human's call). | annejan/tanmatsu-darkforces NOTES.md, 200c6d1; on the badge |
| Level loads are slow in an engine that opens its archive for every asset and reads it with stdio. | Many small unaligned reads, each through FatFs. | One cache of aligned 16 KB blocks under the engine's own file class (6 MB of PSRAM): level loads 2 to 3 times faster, and it took out more patches than it added. | annejan/tanmatsu-darkforces `components/tfe/port/df_files.cpp`, c893009; on the badge |
| Streamed music stops for the rest of a level after one failed read. | FatFs keeps a read error in the open file: every later read fails too. | Close the file and open it again at the same place. Tested on the host with every 9th read failing. | annejan/tanmatsu-blood `tools/host/music/run.sh`, 515a2b1; PC only |
| The second battle, level or load fails for memory; the first one worked. | After a first load PSRAM is in pieces: a decoder that needs one large block finds it once. | Decode in small pieces (row by row here), or keep the block. Test a second load on the badge in every release. | annejan/tanmatsu-openkingdoms c08effb and NOTES.md runs 5 to 10; on the badge |
| The first test on the badge waits for a long data copy. | Data that the test does not use goes to the card too. | Cut the archives down to the files that the test opens, and keep only the headers of sounds: 35 MB in place of about 150. | annejan/tanmatsu-jediknight `tools/host/trim_gob.py`, ae330f5; on the badge |
| Hundreds of small game files over badgelink take long: 283 files went at 17 to 20 KB/s, in 7 minutes. | Each file opens its own connection. | Ask again when an answer is lost: one timeout of a `stat` stopped the tool. One connection for a whole folder, and skip the files that are there with the same size, so that a second run goes on after a break. | annejan/tanmatsu-syndicate `tools/upload_tree.py`, c3fcee3; the rate and the timeout: annejan/tanmatsu-abuse 31983e7, `tools/upload_tree.py`, on the badge |
| (LP core) Does the LP core's memory fit beside the crash records? | `CONFIG_ULP_COPROC_RESERVE_MEM=24576` links next to `tpk_crashlog`'s records, which are RTC no-init data in the same LP RAM. | It does: a crash record survived with the LP core running. Read the section list of the ELF after a change of either. | annejan/tanmatsu-night-shift NOTES.md, 2589f35; on the badge |
| A C++ engine cannot copy or compare files on the card: `copy_file()` always fails with EEXIST. | ESP-IDF's FAT driver leaves `st_ino` and `st_dev` at 0, so Boost's (and `std::filesystem`'s) `equivalent()` is true for any two files. | Give files an identity in a shim header (`fat_identity.h`). An `LD_PRELOAD` library that makes the PC answer as FAT does (case, inode numbers, rename, refused names) shows this without a badge: run it before the first badge run. | tanmatsu-settlers2 `host/test/fat_fs.c`, 8c0f093, not published; ESP-IDF `vfs_fat.c:712`; badge build 1 |
| Saving large data is slow: 2.6 MB in 8.2 s. | `fwrite()` of large data is as slow as an unaligned `write()`: 0.3 MB/s. | Write whole aligned blocks with `write()`, as for reading. | annejan/tanmatsu-settlers2 NOTES.md, build 3; on the badge |
| Loading a map or a savegame is slow though the card reads fast. | A network engine gives every map and savegame from its own server to its own client: a copy to another folder and bzip2 in both directions (s25client). | Patch the copy and the double packing out for a local game. Time each step of loading with a large file, not with a small one. | tanmatsu-settlers2 `patches/memory.py`, 7fccb03, not published; on the badge |
| Internal RAM runs out when the engine starts its own threads. | An engine's `std::thread` gets its stack from internal RAM by default. | `esp_pthread_set_cfg()` just before the engine starts, with `stack_alloc_caps = MALLOC_CAP_SPIRAM`, a size, a core and a name. It applies to threads made by the calling task. | annejan/tanmatsu-fodder `port/of_tanmatsu.cpp`, 7d00e1f; on the badge |
| The log fills with `E scandir: Failed to open directory`. | ESP-IDF 6's `scandir()` logs an error for every folder that does not exist, and an engine probes for many data folders. | `esp_log_level_set("scandir", ESP_LOG_NONE)`. | annejan/tanmatsu-fodder `port/of_tanmatsu.cpp`, 5749750; on the badge |
| A level takes 45 s to load from PAK files. | The engine opens the PAK file again for every file in it (uHexen2 `FS_OpenFile()`: 551 opens for one level). | A pool of open files and aligned big reads under `fopen`, `fclose`, `fread` with `--wrap`: 45 s became about 20 s; the frame rate did not change. | annejan/tanmatsu-hexen2 `components/hexen2/port/h2_files.c`, 434dd1a; on the badge |
| PSRAM runs out at "New game" (`bad_alloc`), with only megabytes of files open. | The engine gives each open file a buffer of the whole file's size (DXX-Rebirth `PHYSFSX_openReadBuffered()`, halving only when malloc fails): a 4.9 MB .pig and a 5.2 MB sound file. | `-Wl,--wrap=PHYSFS_setBuffer` with a 64 KB cap: 3.4 MB free in the menu became 9.3 MB. tanmatsu-descent has the same buffers. | annejan/tanmatsu-descent2 `components/dxx/port/dxx_tanmatsu.cpp`, 91934e3; on the badge |
| One allocation of megabytes fails while a small file loads. | Code written for a PC allocates the largest size and lets the operating system leave the pages out (OpenRCT2's chunk reader: 16 MB for every chunk), and a `std::vector` that grows by `emplace_back()` holds the old and the new block at each doubling. | Count the decoded size first; reserve the count. Massif on the PC shows it as the peak. | annejan/tanmatsu-rct `patch_engine.py` (SawyerChunkReader, S6Importer), run 2, 2459b9e; on the badge |
| A load fails on memory though the game in play fits. | The heap peak of the load holds things the load does not need: the sprite cache, the loading picture, a vector at twice its size. | Look at the peak of a load, not only at the heap in play; make caches at first use and give them back while a level loads. PC peak 25.2 to 20.0 MB; on the badge from "fails" to 4.2 MB lowest free. | annejan/tanmatsu-rct `rct_store_rest()`, 65c39b9; on the badge |
| A switch file on the card cannot be taken away. | The MCP tools have no file delete over badgelink. (`badgelink.sh fs delete` has one, at half a second a file: 151 took 79 s; annejan/tanmatsu-ultima7 b5c0903, NOTES.md; on the badge.) | Let the file's first character be the switch, not its existence; overwrite an index that must be made again with a few bytes. | annejan/tanmatsu-rct `rct_engine.cpp`, run 4, 2459b9e; on the badge |
| A level or park takes minutes to load (141 s). | Thousands of small reads and `stat` calls that cost nothing on the PC: on the badge's FAT a `stat` or an open in a folder of 260 files is tens of ms. Also a cache file made new at every start (18 MB written, 90 s), and an index checked by size and date of every file. | Count the PC build's system calls a file (`strace -f -y -e trace=read,lseek,openat,newfstatat`) before any profile. Keep the cache between starts with a list file written only after the cache is flushed; check an index by count and names from the directory read. 141.6 s became 19.8 s. | annejan/tanmatsu-rct `rct_store.cpp` `OpenKept`, `patch_engine.py` (FileScanner.cpp), 1d9bc19; on the badge |
| `Stack protection fault` or out of memory at the first save, in a game that loads and plays. | Saving is its own memory test: OpenRCT2 0.3.5.1 takes a 16 MB buffer for every chunk it writes, 6 MB more in the encoder, and has a 256 KB array on the stack. | Test a save early. Find large frames in the disassembly first (`objdump -d`, an `add sp,sp,t0` after a `lui t0`). Write chunks in pieces of 32 KB: save 2.5 s, load 5.2 s, 4.7 MB needed beside the park. | annejan/tanmatsu-rct 7b897ed, runs 7 and 9; on the badge |

A task that writes to the card holds its core while the card is busy: `sdmmc_wait_for_idle()` asks again and
again and sleeps for the first time after 100 ms (ESP-IDF 6.0.2, `components/sdmmc/sdmmc_common.c`). Nothing of a
lower priority runs on that core meanwhile. So let a task below the game and the drawing do the writing, also of
a test script's lines: Liquid War's came from the input task, and single rounds took 75 to 85 ms. With
a writer below all others, and the change in `symptoms/6-slow.md` for a worker that has not begun, the longest were 13
and 29 ms (annejan/tanmatsu-liquidwar 7105f4c, `note_task()` in `badge/lw_badge.c`, NOTES.md; on the badge).

## Saves that survive a power cut, and do not stop the game

- **A settings file is a card write too.** Written within a frame it made one of 191 ms; written by the task beside the game, 69
  (annejan/tanmatsu-dune2000 v0.1.0, `settings_keep()` in `port/d2k_front.cpp`, NOTES.md; on the badge, the cause likely).
- **Read what the engine does with a save of another version.** Forsaken printed "You will most likely
  crash..." and loaded it: the code that refused was commented out. Raise the save version with every
  change of what a number in the file means, refuse in the list before the level starts, and let
  the player save over that slot (annejan/tanmatsu-forsaken 9032019, `SaveGameIsOld()` in `patches/engine.patch`;
  PC only). Test an update with the old version's files: `release.md`, "An update".
- **Look whether a saved game is whole before the engine does anything with it.** Return to Castle
  Wolfenstein copies a chosen save over its own `current.svg` and looks only at the map's name in it, so one
  damaged file also spoils the save that "Continue" and a reload after death use. Write the size and a mark as
  the last 8 bytes, and test them before the running game ends: a file without them is shown as damaged and
  never copied (annejan/tanmatsu-rtcw v0.1.0, `FS_SaveIsWhole()` in `patches/engine.patch`; tested on
  the PC with files cut by hand).
- **An emulated disk is written to a copy on the card, never to the player's file**, and one row of the menu throws the
  copies away. When you look for "disk B" in file names, "Disks" is a word: "Two Disks (Disk 1 of 2)" was taken for
  disk S (annejan/tanmatsu-atarist v0.1.0, `frame/disks.c`, `find_number()`; PC only).
  Test it with a script that writes, changes the disk and comes back. That found an engine that forgets the writes when a
  disk goes in over another one; the app now writes them out first (annejan/tanmatsu-atari8 v0.1.0, `host/scripts/disks.txt`,
  `load_disk()` in `main/app.c`; PC only).
- **A saved state with pointers: write each as a region and an offset**, and one that lies in no region as null. To prove
  it, hash the state by parts at each frame, and compare a run that goes on with a new process that loads the file. Load it in
  a new process, not only over a running game: one game had the right colours in the second case and the main
  menu's in the first. A load from the pause menu needs a look too: what the game does a step in each frame, such as a
  fade, does not happen in a pause, and the screen stayed black (a 1990s flying game; the black screen on the badge, the rest PC only).
- A game that saves only at its exit loses everything on a badge that is
  switched off. Save after each race or level too, and make the folder first
  (annejan/tanmatsu-tuxracer 01cff1b; PC only).
- "Write `name.tmp`, remove the old file, rename" is not safe at the first
  save: a cut write leaves part of a `.tmp`, and a reader that falls back to
  it loads it. Write `name.new`, rename it to `.tmp` when it is closed, then
  to the name: a `.tmp` is then always complete (annejan/tanmatsu-picodrive `main/safefile.c`;
  host test).
- **FatFs's rename is not one step.** `f_rename()` writes the new name, removes
  the old one and then syncs (`ff.c`). A power cut in between can leave two
  names for one chain of clusters, and to remove one frees the other's. Without
  a rename: write `NAME.new` with a checksum at its end, sync, write `NAME`,
  remove `NAME.new`. At the next start write a whole `NAME.new` to `NAME`
  again, and remove a cut-off one (annejan/tanmatsu-ultima7 99d12c4,
  `components/exult/port/u7_files.cc`; it saves on the badge, the cuts were
  tested on the PC only). How to test it:
  `diagnostics.md`, "Cut the power on the PC".
  The next save needs a rule too: `NAME.new` can be the only whole copy, when
  the write of `NAME` failed and the game went on. If `NAME.new` is there at a
  save, write `NAME` directly and remove `NAME.new` last; to write `NAME.new`
  first would destroy the good one. A host test stops at each file call in turn,
  twice in a row, as a power cut and as a full card: 1,740 runs, always a whole
  file and never older than the last one that was called saved (annejan/tanmatsu-hocus
  8cb61df, `hp_file_write()` in
  `components/hocus/port/hp_save.c`, `host/test_save.c`; it saves on the badge,
  the faults PC only).
- **Ask what a save does not hold, and allow one only where that does not matter.** A save of Sierra's
  SCI engine keeps every object, but not the place in the scripts: a loaded game starts at the top of the
  main loop. One made in the inventory, a panel or a message has a window that no script closes any more.
  "The player has control", upstream's test, is also true there. The port looks at the script stack and
  allows a save only in the main loop: play, the game's `doit`, the user's `doit`, `GetEvent`
  (tanmatsu-scummvm 483b8dd, `components/scummvm/port/sci_saving.inc`, `inMainLoop()`; ten
  games on the PC, Space Quest 5 on the badge).
- **A save slot can be a folder of files.** Crispy Strife empties the slot,
  copies the played game into it, writes the current map a tic later and looks
  at no write error, so a full card or a power cut loses both saves. Make the
  new save in `<slot>.new`, check that the files needed for a load are there,
  then rename the slot to `<slot>.old` and `.new` to the slot, and delete
  `.old`. At the start, a slot that is missing comes back from a whole `.new`,
  else from `.old`. Look also at what the engine does when the save file cannot
  be opened: here `G_DoSaveGame()` returns with `gameaction` still set, and
  `G_Ticker()` calls it again without end (annejan/tanmatsu-doom c21ba34, `components/crispy/port/strife/strife_save.c`; the
  fault read in the code, a save works on the badge, cuts and a full card PC
  only).
- Copy a save state to PSRAM in the game's frame (31 ms for 141 KB) and let
  another task write the file (500 ms) (annejan/tanmatsu-picodrive `pd_core_state_to_memory()`;
  on the badge).
- One app for several systems needs the system in the save path: two ROMs
  with one name shared a battery file (annejan/tanmatsu-picodrive
  NOTES.md, the run of 12:38; on the badge).
  Settings for each game cannot go in that folder when one must be known before the
  load, such as the region: the system is known only after it. Name their file
  after the ROM's whole file name, ending included, or `Game.md` and `Game.zip`
  share it (annejan/tanmatsu-picodrive be768c4, `main/main.c`, `run_game()`;
  PC only).
- With the power button as the menu key, write the battery RAM and the state to go on
  from when it is pressed, beside the open menu, and not when the player leaves: a
  long press cuts the power after the menu has opened. First read whether the
  core's state holds the battery RAM. PicoDrive's does not. If it does, going on
  from an old state puts an old save back (the same commit; PC only). On the badge a
  state of 75 to 141 KB took 343 to 654 ms to write, with `fsync()` and two
  renames: not always inside the half second that a held power button leaves. So
  write it by the way of `.new` and `.tmp` above, and a cut leaves the state of the
  time before (888f6ad, NOTES.md, "The menu on the badge"; no cut was
  tried on the badge).
