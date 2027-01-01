# Choosing a game and an engine

This file is the go or no-go check for a candidate game, and the choice of
the upstream code to port. Read it before the first clone, and again each
time the human names another game. It covers what fits the badge, what does
not, the licence checks before the first commit, and the native build that
comes before any cross build. Hardware facts, flashing and packaging are in
the `tanmatsu` skill. The evidence is six ports. Supaplex, a seventh port by
the same process, is named where it adds something. `+N` means minutes
after the first prompt of that session. "The session's reason" marks a
reason that a port session gave and that was not checked again for this
file.

## The check, in order

Stop at the first "no" and tell the human. Red Alert's "no" to the engine
that was asked for, with a route that does fit, came at +1.

1. **List every code base for the game.** Look for the original source
   release, a maintained source port of it, and a reimplementation. Note the
   language and the build system of each. Also search for a port to another
   small machine: its notes name the traps. A Duke3D reader found a
   microcontroller port that had changed the mixer from `double` to `float`;
   the badge port did the same before its first run.
2. **Find the software renderer before you pick anything.** Read the list of
   renderer backends, the list of platform folders, and the renderer switch
   in the build file. Do this before you take a cut-down variant: OpenLara's
   lead chose the GBA engine at +1 and wrote "There may be a software GAPI
   backend in the tree, but I'm not sure it exists and I haven't checked".
   One `ls` of `src/gapi` shows `sw.h`.
3. **Check that the software path still builds.** A path that upstream no
   longer tests can be broken. See "Build natively first".
4. **Count the platform calls.** Run this on the engine folders. With a
   native binary, `nm -D --undefined-only` gives the exact list. Descent's
   list was about 60 SDL 1.2 functions (the session's count).

   ```
   grep -rhoE '\bSDL_[A-Za-z0-9_]+|\bMix_[A-Za-z0-9_]+' \
       --include='*.c' --include='*.h' . | sort | uniq -c | sort -rn
   ```
5. **Read the minimum hardware on the box of the original game.** Compare it
   with "Limits".
6. **Find the big memory users.** List every large static array, every cache
   that is sized from the data, and every loader that reads a whole file.
7. **Read the licences.** See "Licence checks".
8. **Find the game data.** Search the disk for the archive name first. Then
   ask the human which edition they own. Check which edition the engine
   reads.
9. **Tell the human the choice in three lines and wait for "yes".** Only then
   start readers or writers. See "Engine decision", and `delegation.md` for
   the fan-out.

## Limits

| Resource | Number | What was measured, and where |
|---|---|---|
| CPU | 2 RISC-V cores at 360 MHz, single-precision FPU | `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=360` in the generated sdkconfig of a build. 360 is the ceiling: the badge builds for chips below revision 3 (`CONFIG_ESP32P4_SELECTS_REV_LESS_V3`), and 400 MHz was refused there ("invalid CPU frequency value", annejan/TIC-80 `src/system/tanmatsu/README.md:147-150`). `double` maths runs in software: Duke3D's mixer "does not keep up" in `double` (tanmatsu-duke3d: components/duke3d/CMakeLists.txt, comment at `duke_audio_prefix.h`). Measured since: TIC-80 builds Lua with `LUA_32BITS` (float numbers, 32-bit integers); a heavy scene went from 171 to 57 ms a frame (annejan/TIC-80 a6be423, shipped in nesbox/TIC-80 8c19b30, `cmake/tanmatsu.cmake`). |
| GPU | None | The PPA scales and rotates a finished picture. It draws no triangles. |
| PSRAM | 32 MB; 28443112 bytes free at the first heartbeat, before the game opens sound and video | Heartbeat line in the log of a Duke3D debug build (tanmatsu-duke3d: components/duke3d/port/duke_tanmatsu.c, `heartbeat_task()`). In the menu and in play 13.6 to 14.3 MB stayed free (about 13.0 MB after video mode changes), with a 12 MB engine cache. |
| Internal RAM | 330679 bytes free at the first heartbeat; about 64 KB free in play | Same log. 64 KB is the reserve that `CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL=65536` keeps. In Duke3D internal RAM was the tight resource. Red Alert and System Shock hit the PSRAM limit instead (see "Hard signs"). Check both. |
| App image | 3200K at most: the launcher's AppFS bootloader maps the first 50 64K pages of an app (`scaffold/size-and-make.md`). 2 MB with the partition table as the template has it | The build checks against a 2048K app partition ("Smallest app partition is 0x200000 bytes"; `partition_tables/16M.csv` in each port). Duke3D's first build was 0x1375c0 bytes. badgelink listed Descent at 2010K. A Red Alert debug build with network play reached 2079568 bytes. |
| App flash on the badge | 8128K for all apps together | As badgelink reports it. Four of the six ports took 6428K. A full AppFS does not rule a game out: an app installed in `/sd/apps/<slug>/` is copied into AppFS when it starts (tanmatsu-launcher: main/app_management.c, `app_mgmt_cache_to_appfs()`). See `shared-badge.md`. |
| Data transfer | About 60 to 73 KB/s over the badge link | Four uploads of level files, timed by the port sessions (`storage-memory.md`). A card reader is the fast way. |

Frame rate follows the pixel count. Duke3D keeps a frame of up to 320x240
in internal RAM and a larger one in PSRAM. The tanmatsu-lara README says of
the software renderer that each pixel "reads and writes depth and colour in PSRAM". Plan
for the game's own resolution, not for 800x480.

None of the six ports measured the raw PSRAM bandwidth; others did
(`storage-memory.md`: a cache miss costs about 230 cycles, and past the L2
cache reads run at about 118 MiB/s on a faster chip). Estimate a floor:
bytes that the renderer reads and writes for each pixel, times the pixels
in a frame, divided by the bandwidth that you measure with a `memcpy` loop
on the badge. Both cores share PSRAM. Descent moved its 8-bit to RGB565 loop to the
second core and the game slowed down by as much as the loop took off: "both
cores share PSRAM bandwidth" (the session's finding; the change was
reverted).

| Port | Picture | Frames per second | Source |
|---|---|---|---|
| Duke Nukem 3D | 320x200, 8-bit | about 45 | README |
| Duke Nukem 3D | 640x480, 8-bit | about 12 in a level | README |
| Shadow Warrior | 320x200, 8-bit | 35 to 43 in the first level | README |
| Shadow Warrior | 800x480, 8-bit | 14 | README |
| Tomb Raider | 400x240, RGB565 with depth buffer | about 27 to 30 | README |
| Tomb Raider | 800x480, RGB565 with depth buffer | about 10 | README |
| Descent | 800x480, 8-bit | about 15 in the levels | README |
| System Shock | 640x480, 8-bit | 28 to 31 in play | Debug log on the badge, version 0.2.0 (tanmatsu-shockolate 35481ff), from the port session. Exact faster mappers raised it from about 20. |
| Red Alert | 640x400, 8-bit | 34, steady | Debug log on the badge (tanmatsu-redalert d6f119b, issue #4). The present task is the limit (`display.md`). |
| Supaplex | 320x200, 8-bit | 35 to 47 in the levels | Debug log on the badge, version 0.2.0, from the port session. |
| Diablo | 640x480, 8-bit | 40 to 41 in town | Debug log on the badge, build 4 (tanmatsu-devilutionx 1e1e891): PPA colour conversion and a flip on the panel's refresh signal (`display.md`). 30 to 31 with the CPU conversion and the fixed flip wait. |

## Good signs

| Sign | Why it matters | Example |
|---|---|---|
| A matching decompilation of the game's exe exists | It is a port source, and its platform surface can be measured exactly: match the exe's import names (`objdump -p`) against the source. Say in one plain sentence in the README where the code comes from, ship no game data, and link to the shop that sells the game. That the code is reverse engineered is no question for the human: they decided it for all their ports (2026-12-30). The play test by hand before a release stays. | Total Annihilation through Byte Tactics (3,267 of 3,267 functions match): 236 imports, of which the game source calls 167 at 740 sites in 63 of 277 files; 29 regions of hand-written x86, 25,223 bytes, to rewrite in C. First badge build plays a skirmish (annejan/tanmatsu-bytetactics NOTES.md, "Measured so far", 9bb5b73 and a63ca2a; the counts on the PC). |
| The engine has a hardware interface of its own, and the game is turn-based at 320x200 | The port is that one interface; nothing in the engine changes, and no frame rate has to be won. | 1oom's `src/hw.h` (Master of Orion): from scout to first play in one session, no engine patch, played on the first boot (annejan/tanmatsu-moo, 969ab2c; on the badge). |
| Source released, or a maintained source port of it | Current GCC builds it. The platform sits behind a few files. | All six. Red Alert's video, keyboard and sound backends are separate upstream files; the port adds its own next to them (tanmatsu-redalert: components/vanillaconquer/CMakeLists.txt). |
| A software renderer in upstream, or a backend for a weak console | No renderer to write. | OpenLara: `_GAPI_SW` is set for `__SDL3__` (a desktop build), `__BITTBOY__`, `__MIYOO__` and `__NDLESS__` (tanmatsu-lara: components/openlara/src/core.h). The SDL3 build gives a native test of the software path. The Bittboy build runs 320x240 in 16-bit colour (upstream OpenLara: src/platform/bittboy/main.cpp). |
| Original minimum of a 486 or Pentium and 8 MB | The badge has more of everything except fast RAM. | Red Alert: 486/66, 8 MB, 640x400 in 8-bit colour (the session's reason). Duke3D: "The DOS game ran in 8 MB" (tanmatsu-duke3d: components/duke3d/CMakeLists.txt, `tiles.c` patch). |
| 8-bit paletted output | One byte for each pixel. A 320x240 frame is 76800 bytes and fits in internal RAM, which is "several times faster than PSRAM" for a column renderer (tanmatsu-duke3d: components/duke3d/port/sdl12_video.c, `INTERNAL_SCREEN_SIZE`). The palette step can go to hardware. | Descent: the PPA blend engine converts 8-bit to RGB565 through a 256-entry table, "8 ms a frame instead of 17 ms on the CPU" at 800x480 (tanmatsu-descent: components/esp_driver_ppa/, `ppa_blend_set_l8_clut()`, 3ec8053). How to call it belongs to the video part of the port layer. |
| Upstream has null or stub drivers | That list of files is the platform contract: each file is one thing that the port must supply. | Vanilla Conquer has `video_null.cpp` and `soundio_null.cpp` (tanmatsu-redalert: components/vanillaconquer/vc/common/). The first Red Alert build ran with the null audio driver. Quake's source release has `*_null.c` files for video, sound, input and system (not one of the six). |
| The engine loads the original data files | No converter step for the human. | OpenLara's full engine reads the original level files. The console builds of its cut-down engine need a packer tool first. |
| Data that the human can get legally | The app binary never holds data. Freeware data that upstream distributes can come along in the app repository package (`release.md`). | Supaplex: the data is freeware and is in OpenSupaplex's repository; the package lists it as `assets` (tanmatsu-supaplex be569d4). Otherwise the CD images that Electronic Arts released as freeware in 2008 (Red Alert), shareware (Descent 1.4, Duke3D 1.3D), or the human's own Steam or GOG copy (all six READMEs). |
| A sibling port already has the shim | Copy, do not write. | Duke3D took Chocolate Duke3D because it is the SDL 1.2 variant, and Descent had an SDL 1.2 shim (reader report of the Duke3D session). The first boot, at +49, was the playable one. Supaplex took the scaffold from Shadow Warrior, `display.c`, `sdlog.c` and the audio task from Duke3D, `crashlog.c` from Descent, and `badge_hid` with the OpenLara fixes. The human named the game at +6; it started on the badge at +42, after 8 minutes of waiting for the badge, and the human answered "it works great" at +44 (session log; first commit 0e458a6). |

## Hard signs

| Sign | What it costs | Example |
|---|---|---|
| OpenGL is the only renderer | A renderer must be written. Not done in any of the six. Quake III did it after them, for a fixed-function GL 1.1 renderer (`renderergl1`): a software GL that collects a frame's triangles and draws them in bands. What a real GL hides and such a library must do: the engine's arrays may change after `glDrawElements()`, so a recorded frame copies them, and the texture's parameters too; a texture upload waits for the frame that still reads the texture; `GL_EQUAL` needs the same depth value from each pass, so every path computes depth in one way (annejan/tanmatsu-quake3 `components/softgl`, 8f6b20f; build 1 at 7.7 to 10.8 fps with bots, build 13 at 15.9 fps in the demo `four`, on the badge). | OpenLara's GL backends were deleted from the vendored tree. Shockolate's `OpenGL.cc` is left out of the build; upstream has stubs for that (tanmatsu-shockolate: components/shockolate/CMakeLists.txt). |
| The software renderer is old or unused upstream | Expect to repair it. | OpenLara's `sw.h` had its depth buffer commented out, no near-plane clipping and affine textures. The software path also could not load TR2 or TR3 levels. Fixes: tanmatsu-lara 08983b7, b37dfb2, 89eee38. DXX-Rebirth's SDL 1.2 video file did not link (see "Build natively first"). |
| A managed runtime (.NET, Java) or a large framework | No runtime exists for the target. A rewrite is a new engine, not a port. | OpenRA was asked for and turned down: C# on .NET, an OpenGL GPU, hundreds of MB of RAM (the session's reasons). The original C++ engine was ported in its place. |
| A JIT or a dynamic recompiler | Possible, with work. Not in any of the six. | HowBoyAdvance runs a gpSP dynarec in an AppFS app on the badge: it allocates a page-aligned PSRAM block, maps the same physical pages a second time as executable (`esp_mmu_map(..., MMU_MEM_CAP_EXEC, ESP_MMU_MMAP_FLAG_PADDR_SHARED)`), and after writing code syncs the caches and runs `fence.i` (Irak4t0n/HowBoyAdvance `components/gpsp/gpsp_esp.c:82-132`, `cpu_threaded.c:262-298`). Its log gives 49-69 fps against 28-44 for the mGBA interpreter it replaced (`DEVLOG.md:9`). The second mapping is not needed with the template's configuration, and the costs are measured: "A JIT on the P4: what was measured", below. |
| A loader that reads a whole file and then copies it | Two copies of a big file do not fit. | Shockolate's intro movie is 14.4 MB; upstream loads it and copies it, 29 MB at once. The port reads it straight into the player's buffer (tanmatsu-shockolate: components/shockolate/port/movie_tanmatsu.c, `__wrap_AfilePrepareRes()`, 89cff77). |
| A cache or buffer sized from the data | It takes the PSRAM that the game needs. | Red Alert kept every sprite frame uncompressed: 12 MB plus 2 MB for each theater. A new game ran out of memory (tanmatsu-redalert: components/vanillaconquer/port/vc_tanmatsu.cpp, `__wrap__Z27Check_Use_Compressed_Shapesv()`, 41e2718). Duke3D's cache would be 20 MB for the Atomic Edition; the port caps it at 12 MB (`DUKE_CACHE_SIZE`). |
| Large static tables with start values | `.bss` can go to PSRAM with a linker fragment. Data with start values cannot, and lands in internal RAM. | Shadow Warrior has 176,875 bytes (about 173 KiB) of such tables and needed a compiler launcher to move them (tanmatsu-shadowwarrior: components/shadowwarrior/tools/data_image_cc.py, 11e5f4c). Red Alert's native build showed data 32984 and bss 766504 bytes: no problem there. |
| Hot loops in `double` | Software floating point. | Duke3D's mixer and reverb: a prefix header makes `double` a `float` for the audio files only. In Little Big Adventure 2's 3D code `float` cut a turn to a third or a fifth in a RISC-V simulator, and in 6 of 8 scenes no pixel changed (annejan/tanmatsu-lba2 18026af, `tools/float.patch`, `SCOUT.md`; PC only). |
| A modern rewrite with raised limits | Static arrays far past the original's RAM: read `.bss` first. | KeeperFX 1.4.0 (86038e0): 77 MB of static arrays (12,288 things of 2,244 bytes, 170x170 maps, a 16 MB polygon pool) and 98 MB of heap in level 1, where Dungeon Keeper needed 16 MB (tanmatsu-keeperfx NOTES.md, not published). OpenRCT2 (9de72181): 158 MB of heap with the smallest scenario, of which one 73.6 MB state block (65,535 entities of 512 bytes, a `std::vector` for each of 1001 x 1001 tiles, 1,000 rides of 16 KB) and 46 MB of sprites held whole; 7.5 MB as RV32 `-Os` before any library. Its CPU cost would fit (0.5 to 2.5 M host instructions a tick, 18 to 49 M for a full 800x480 redraw) (annejan/tanmatsu-rct `SCOUT.md`, ed100e2; PC only). That is `develop`: the release `v0.3.5.1` loads a park on the badge, see "An old release of a modern rewrite" at the end of this file. |
| The engine cannot save, or restores only a part | Saving must be written. Nobody may have missed it. | OpenRW's `SaveGame::writeGame()` was a stub, and its reader of the PC format restores a part only. The port saves where the game's own script asks for it (the door of the hideout): then the state to keep is small, about 58 KB, and the script puts the player back (annejan/tanmatsu-gta, engine `rwengine/src/engine/SaveState.cpp`, c29d2f98; build 56, on the badge). |
| A build system with a configure step | The configure result must be written by hand for the cross build. | DXX-Rebirth (SCons). Solved by a native build first. |
| The data that the engine reads is not the edition in the shops | The human has to find the right one. | Shockolate needs the DOS CD data; the floppy version does not work (README). Shadow Warrior: the `SW.GRP` in the root of the Redux release is changed and is not the original (README). A re-release can hold the game more than once: Steam's Little Big Adventure has the files of 1994 in `DotEmu/original`, with the MIDI music that the port plays, beside new ones with MP3 (tanmatsu-scummvm b516c36, README; the 1994 files on the badge). A GOG folder can hold two versions of one game: `GAME.GOG` of Crusader: No Remorse is the CD image with 1.01, which the engine does not support, and the folder beside it has the patched files of 1.21. Take the folders out of the image first, copy the installed folder's over them, and say in the README that the order matters (tanmatsu-scummvm f9f85e9, README.md, "Crusader"; the recipe on the PC, 1.21 on the badge). |
| A re-release holds the same game several times. | 1.7 GB on the disk, and the copy that starts has formats the port does not play. | Little Big Adventure on Steam: the 1994 files in it have MIDI and VOC and are the whole game in 165 MB; the new ones have MP3 (tanmatsu-scummvm README). The Outlaws remaster on Steam has the 8-bit game beside its new art: 197 MB of 7.4 GB (annejan/tanmatsu-outlaws 5177b9c, `SCOUT.md`). |
| The data is a remaster, newer than the engine's source. | Less than it looks: the level files may be the old ones, but with types that the engine does not know, which index its tables out of range. When you leave such a thing out, keep its place in the table: files name things by number. | Forsaken Remastered (GOG 1.4.1): the loaders of the 1998 source read all 63 level files to their end. New enemy and pickup types have no code; sprite lists, level lists and menu fonts need a converter. Skipping the enemies moved every later one up a place, and events woke the wrong one (98 of 105 in one mission). Test each level with address checks (annejan/tanmatsu-forsaken 9032019, `KeepMissingEnemy()` in `patches/engine.patch`, `tools/mkdata.py`; PC only, two of the missions also on the badge). |

## Engine decision

1. **Take the maintained source port, not the original release.** Descent:
   DXX-Rebirth builds with a current GCC and hides the platform behind SDL
   and PhysicsFS; the 1997 release is DOS code with assembly (the session's
   reason).
   A software renderer beats maintenance. If no maintained port keeps the
   software renderer, take the software path of the original release. The
   badge has no GPU (see "Limits"). Descent's Rebirth on SDL2 was turned
   down for this reason.
2. **Take the full engine when it has a software renderer.** OpenLara's full
   engine at 400x240 gives the PC game. The cut-down engine draws 240x160 to
   320x240, and its console builds read packed levels (upstream OpenLara:
   src/fixed/common.h, `FRAME_WIDTH` and `USE_FMT`).
3. **Take the variant whose platform layer is thinnest, or matches a shim
   that a sibling port has.** JFShadowWarrior reaches SDL video and input
   through one file, `sdlayer2.c`; the port replaces that file and has no
   SDL shim at all.
   Some engines keep the whole platform behind one class or struct, and
   need no shim either: REminiscence (Flashback) has the class `SystemStub`
   (annejan/tanmatsu-flashback f6a9a15, `port/fb_stub.cpp`), cyxx/blues (Prehistorik
   2) one struct of functions in `sys.h` and one in `mixer.h`
   (annejan/tanmatsu-prehistorik2 82b258d, `port/pr_sys.c`, `port/pr_mixer.c`).
   Neither port is published; PC only.
   An engine in Go has no compiler for the P4, but a program can translate it.
   Pinball Illusions' tables came from Go to C++ with a translator of 1,600
   lines on top of `go/types`, in one night (annejan/tanmatsu-pinball 989ea82,
   `tools/go2cpp`, branch `illusions`; 60 pictures a second on the badge). Let it
   print each place where C++ may evaluate calls in another order, and look at them
   all. Prove it with hashes of picture, colours and sound for each frame, with
   keys by chance: 120,000 frames of each of four tables were the same. Start a new game
   often, or most of the frames compared are the demo (45bb7b7, `compare.go`; PC only).
   **With no source port, look for a remake on any engine.** OutlawsVR (Unreal, MIT) gave Outlaws' file formats, the
   rules of the level scripts and the numbers of the player's body; its engine code was of no use
   (annejan/tanmatsu-outlaws b9179a0, `SCOUT.md`).
4. **Replace the platform library, do not port it.** None of the six ports built SDL or
   OpenAL for the badge. Each wrote only the functions that its engine
   calls. For SDL 1.2 the headers come from sdl12-compat (Zlib) and only the
   functions are new. An SDL3 port for the P4 exists: openjazzfortanmatsu
   uses it (`components/sdl`, `georgik__sdl_bsp`). The six engines needed
   SDL 1.2, SDL2 or no SDL, so none used it. For an engine on SDL3, try
   that port first, and know what it lacks
   (daandobber/openjazzfortanmatsu, fe09314):
   - The glue to the BSP is 23 lines (`components/georgik__sdl_bsp/esp_bsp_sdl.c`),
     with the panel reported as landscape and no touch.
   - The registry component builds no SDL audio at all
     (georgik/esp-idf-component-SDL `sdl/CMakeLists.txt`, 147221b). This port
     added SDL's audio core with only the dummy driver
     (`components/sdl/CMakeLists.txt:7-15`). It patched the dummy driver to
     write I2S (`SDL_dummyaudio.c:50-107`), and SDL's audio thread
     needed 16384 bytes of stack where the default is 3 KB
     (`SDL/src/audio/SDL_audio.c:1853-1857`). OpenJazz itself bypasses SDL
     audio with its own I2S task.
   - Its video driver draws with one framebuffer, in 8-line chunks, each a
     PPA scale and rotate into an internal buffer and a blit: 25 round trips
     for a 320x200 frame (`src/video/esp-idf/SDL_espidfframebuffer.c:198-248`).
     Replace it with the two-buffer path of `display.md`.
   - It shares the DPI panel's one callback slot with the BSP; unregister
     before freeing the semaphore (`:277-286`, e09c062).
5. **Settle the choice with the human before any fan-out.** OpenLara started
   5 readers at +3, 3 of them on the GBA engine. At +4 a side agent's note
   warned that the port would look like the GBA version. The human asked
   whether the badge could do better than the GBA version, and the lead found
   `sw.h`. At +6 the human chose the full engine. The
   3 GBA reports were obsolete. A producer cannot see the screen; the
   human decides how the game must look.
6. **Say what the choice leaves out.** Tell the human which features go:
   network play, movies, music format, add-ons. Descent's README says
   "Network play is not supported"; Red Alert's says network play is
   "untested".
7. **Too big for 50 AppFS pages: put parts in overlays on the card.**
   tanmatsu-scummvm links each engine as a plugin that runs at one fixed
   4 MB PSRAM area, against the app's symbols (`ld --just-symbols`). The
   loader copies the plugin there, syncs the cache and runs its
   constructors: no relocation and no symbol table. Link the app with
   `--undefined=<symbol>` for each symbol a plugin needs, or `--gc-sections`
   drops it. The plugin head holds the app ELF's SHA-256, and the loader
   refuses a plugin from another build, so every app change means
   installing all plugins again; keep debug and release plugins in separate
   folders (`components/scummvm/plugin/link_plugin.py`, `plugin.ld`;
   `port/tanmatsu_plugins.cpp:58-60` search order, `:122` hash check;
   29b6eb8; on the badge). The pattern fits any engine with several game
   modules. tanmatsu-doom loads one of three Doom-family engines this way:
   the three did not fit one binary (each about 205 KB of `.data` in
   internal RAM), and one plugin at a time was faster than the fat binary,
   69.3 against 63.2 fps in a timedemo, with 169 KB of internal RAM free
   against 30 KB (`components/crispy/plugin`, db26e03; on
   the badge). The trap: `symptoms/12-build.md`. Two faults a review found
   in that loader, neither seen as a failure on the badge, both fixed in
   68db3d0 (SCUMM, Z-Vision and SCI loaded and played one after the other;
   on the badge):
   - It published the code with `cache_hal_writeback_addr()` and
     `cache_hal_invalidate_addr()` and took no lock
     (`port/tanmatsu_plugins.cpp:258-259`, 9a9d0e3). Use
     `esp_cache_msync()`: "A JIT on the P4", below.
   - `plugin_externs.py:32` counted a weak undefined symbol (`w` or `v`
     in `nm`) as defined. The app then does not keep it, and it is 0 in
     the plugin with no error. Count `U`, `w` and `v` as undefined
     (tanmatsu-dosbox `components/t386/plugin/plugin_externs.py`, a28cf5f,
     `t386` branch). In ScummVM the only symbol this added was
     `__cxa_pure_virtual`.
   - A plugin of another build is refused with "Could not find suitable
     engine plugin", which tells a player nothing. Show the file that does
     not belong and what to copy (annejan/tanmatsu-grim
     `port/tanmatsu_plugins.cpp`, 0604e74). The app holds its compile time,
     so a tag's build is another build than the branch's: take app and
     plugin from the same run, for the store too.
   - Not a fault, a limit: the app fills up before the plugins do. Each
     engine's detection, and the core code it is the first to use, goes into
     the app: 225 KB for four engines (3,006,032 to 3,230,784 of 3,276,800
     bytes). A whole family can fit one plugin: `ultima` is 2.4 MB in a
     debug build, 1.8 MB in the size build. Link it whole before you plan a
     split (tanmatsu-scummvm, 2026-12-26; not run on the badge).

   tanmatsu-dosbox loads a second engine this way: tiny386 with
   tab5-pc's JIT as a 1.1 MB plugin in PSRAM, next to DOSBox Pure in a
   2.7 MB app. Wolfenstein 3D ran at the same 16 frames a second as
   linked in (a28cf5f, `t386` branch; on the badge). Guard the release
   build: with the only call into the loader in a debug path, the release
   app had no plugin area and the plugin link failed in CI; that build now
   leaves the plugin out (a28cf5f). The translator keeps a pointer in
   `tp`, where picolibc keeps `errno` and stdio, so the app uses newlib
   (`sdkconfigs/tanmatsu`, `CONFIG_LIBC_NEWLIB`). With the code cache in
   the PSRAM heap it ran 28 to 37 M guest instructions a second in
   Wolfenstein 3D's menus (NOTES.md, not published; on the badge).

## An emulator instead of a PC game

This skill is written for PC games, but the same producer process ported a
SNES emulator (tanmatsu-snes 803052a). What differs:

- **Pick a core for the P4: speed, the chips it covers, the licence.**
  Adafruit Retro_Metro's SNES core (`src/machines/snes/core`,
  pico-snesPlus, C snes9x) builds unchanged as a submodule with
  `file(GLOB core/*.c)` and `COMPILE_OPTIONS "-w;-O2;-fno-strict-aliasing"`
  (`components/snes/CMakeLists.txt`). Its port API is plain C:
  `port_alloc_*`, `S9xInitDisplay`, `S9xReadJoypad` with bit 31 for
  "connected"; `S9xMixSamples` takes at most 660 stereo frames per call.
- **Measure the core on the badge first.** At 360 MHz, Donkey Kong Country
  runs at full speed; a Mario Kart race takes 15.5 ms of emulation of a
  16.6 ms frame, Mode 7 about 18% of it and the SPC700 about 7%.
  PicoDrive ran ten commercial Mega Drive games at full speed, 8.1 to 12.7
  ms a drawn frame ("Scouting an emulator: PicoDrive, and the method").
- **The emulator keeps time from the sound.** Measure the codec's real rate
  and leave room in the ring (`audio.md`, "Who keeps time"). Present with a
  mailbox and a stride (`display.md`).
- **For an old console look first at Paul Robson's repositories (github.com/esp32-systems).** Engines for many machines in
  one shape, written for the ESP32-P4. The 7800 and the 5200 are MIT; some others are GPL-3.0, so check each one. With the
  engine as an unchanged submodule a new console took four small headers, a pace, a line of pixels and a menu
  (annejan/tanmatsu-atari5200 v0.1.0 and annejan/tanmatsu-atari7800 v0.1.0, `components/`, `main/`; on the badge).
- **For a home computer of the 1980s look first at rlucencic's `esp32*` repositories.** Atari ST and 800XL, C64
  and C128, Amiga, CPC, MSX, Spectrum, early Macintosh, Apple IIGS and more, MIT by their GitHub pages, for the
  M5Stack Tab5, which has a P4 at 360 MHz too. The ST's machine is a plain C component without board code: the
  caller gives the memory and runs a frame at a time (`st.h` of esp32ste 7071242). With 41 KB of it in internal RAM,
  a frame of an 8 MHz ST with its picture took 8.4 to 12.5 ms of 20, mean over 5 s (334e961; on the badge).
  Its 68000, Musashi, also links SoftFloat, under a licence of its own, because the instruction table names the 68040's
  FPU. `-Wl,--wrap` with two empty functions keeps it out, and a script looks for it in the ELF and the map
  (annejan/tanmatsu-atarist v0.1.0, `main/machine.c`, `tools/check-softfloat.sh`, NOTES.md).
  The 800XL and 130XE (esp32xl cf372ff) became a second app that uses the ST app's `frame/` unchanged
  (annejan/tanmatsu-atari8 v0.1.0, NOTES.md, "Decisions").
- **A core without a build for the badge can stay an unchanged submodule.** Put headers with the names that the core asks
  for in a folder of your own, in front of its include path. For one file with a fault, add `-include` with a small header to that
  file only (annejan/tanmatsu-atari7800 v0.1.0, `components/atari7800/CMakeLists.txt`, `shim/`; on the badge).
- **Two machines in one engine can count the sound's time in two units.** After a 7800 game, a 2600 game had no sound for as
  long as the first one had run. The test plays one machine for a long time, then the other, and counts the samples
  (annejan/tanmatsu-atari7800 v0.1.0, `shim/sound_time.h`, `host/test_sound.c`; PC only).
- **Make an emulator's timers exact before you make it faster.** Handy predicted a timer from "now" and not from its last
  count, so the result depended on how often anything looked at it, and every optimisation changed the program's run. With
  exact timers the run is the same to the byte with and without an optimisation, and that check finds real faults
  (annejan/tanmatsu-lynx bd63465; PC only). Then: run until the next event, no events for silent channels, a timer's count
  by subtraction. *Elements* went from 5.6 to 1.2 million PC instructions a frame (NOTES.md, "Cost"; PC only).
- **PC instructions give the badge's time within a quarter.** With the hot code in internal RAM, one PC instruction took 3 to
  4.5 ns on the badge in two emulators, so callgrind shows on the first evening whether a core is fast enough
  (annejan/tanmatsu-lynx v0.1.0 and annejan/tanmatsu-atari7800 v0.1.0, NOTES.md, "Cost"; on the badge).
- **Look at each single frame, not only at the mean, and take demos of the scene.** Those were three times heavier than the
  homebrew games. A counter around the engine's frame on the PC showed three frames four times as heavy as the mean, at the
  same numbers as on the badge (annejan/tanmatsu-lynx v0.1.0, NOTES.md, "Cost"; on the badge).
- **A new feature of an engine may never have met the real ROMs.** esp32xl answers for a tape in unit 1, but the Atari's
  systems ask with unit 0, so no tape was found. Make a small file of each kind that the app takes and load it with each
  ROM. A `--wrap` around the one function mends it with the submodule unchanged (annejan/tanmatsu-atari8 v0.1.0,
  `host/make_tests.py`, `__wrap_sio_patch()` in `main/machine.c`, NOTES.md; PC only).
- **Compare how often the engine speaks with how often the real chip does.** esp32ste sends the ST a packet at each
  call of its joystick function, and programs that read the keyboard themselves took those for keys. Call it on a
  change only, and look up when the chip says a state again (after a reset, after a mode command). A ROM of a few
  instructions that the test makes itself shows each byte that the machine gets, with no file of the owner's
  (annejan/tanmatsu-atarist v0.1.0, `machine_joystick()` in `main/machine.c`, `host/test_keyboard.py`; PC only). 71 sets of
  demos found this and a second fault that one game had not shown.
- **Garbled lines: log each write to the picture's registers with its line and cycle before you repair.** The engine took the STE's
  fine scroll once a frame, and a demo writes it for the next line at the end of each line. To test such a file
  alone, `#include` it in a test that plays the CPU's clock, and run the same test on the unchanged file, where it must
  fail: 4,758 of 10,003 checks did. When each line begins with a blit, look for the
  bus: the blitter takes 4 cycles to get it and 4 to give it back, and without them the picture drifts 8 cycles a
  line (annejan/tanmatsu-atarist v0.1.0, `patches/esp32ste-video.patch`, `esp32ste-blitter.patch`, `host/test_video.c`; PC only).
- **Name the pad buttons per pad** (`input.md`, Button numbering).
- **A coprocessor can go to the second core unchanged.** tanmatsu-snes runs
  the Super FX on core 1 by wrapping the core's entry points
  (`-Wl,--wrap=S9xSuperFXExec,--wrap=FxFlushCache,--wrap=fx_dirtySCBR,--wrap=fx_updateRamBank,--wrap=FxReset`):
  the CPU sees GO set while the job runs, as on the real chip. Star Fox went
  from 46 to 60 frames a second run. The two cores share PSRAM: drawing a
  Star Fox picture took about 38.6 ms with the Super FX on core 1 against
  35.5 ms on core 0, about 8% dearer, and the offload still won (60-63
  against 44-51 frames a second). The Amiga saw the same: at 50 pictures a
  second on core 0, the heaviest scene put core 1 at 89-94% with gaps in
  the sound, not at 44 (`components/snes/CMakeLists.txt`,
  `port/superfx_async.c`, 1b5db0f, log of 8a0f99a; tanmatsu-amiga 0.3.1
  debug figures; all on the badge, the Amiga's a correlation).
- **Skip drawing by cost, not by the ring alone.** Keep running averages of
  what a drawn and a skipped frame cost, draw at least 1 frame in k, and
  draw an extra one only when the ring holds its low mark plus the draw's
  own cost. A ring-only trigger kept drawing 38 ms frames and starved the
  sound; with the averages a Star Fox run drew 12 to 15 frames a second
  with 0 underruns (`snes_port.c:722-750`, 1b5db0f; on the badge).
- **Raise the starting task while it creates a core-0 task of equal or
  higher priority.** The SNES emulator task (priority 5, core 0) starved
  `app_main`, and the USB host started 50 s late, so the gamepad was dead
  after a resume. The fix sets the creating task to 6 for the set-up
  (`snes_port.c:923-940`, da0ef6b; on the badge). Where the USB host
  starts and on which core: `input.md`, "USB devices:
  components/badge_hid", section "Start it", and the bullet "Keep the game
  task off the USB host tasks' core, or below them" under "The BSP queue
  has 32 places and drops events".
- **Give the core's own threads a PSRAM stack before it starts them.**
  DOSBox Pure runs the emulation in a pthread with a 2 MB stack and does
  not check what `pthread_create` returns (`include/dbp_threads.h:2,26`,
  libretro/dosbox-pure e39497e). ESP-IDF puts pthread stacks in internal
  RAM by default, so the create fails, and `retro_get_system_av_info`
  waits for ever for the first frame (`dosbox_pure_libretro.cpp:3341`).
  Call `esp_pthread_set_cfg()` with `stack_alloc_caps = MALLOC_CAP_SPIRAM |
  MALLOC_CAP_8BIT` on the task that loads the game, before every load and
  restart (tanmatsu-dosbox `components/dosbox/port/dbp_tanmatsu.cpp`,
  `set_emulation_thread_config()`, 0591ef3).
- **Count an emulated program's instructions by address first.** One loop of 25
  instructions, which draws 20 letters, was two thirds of Pinball Dreams. In C
  behind an interrupt it took a frame from 13 to 7 ms and the pictures from 17
  to 37 a second to 60 to 70 (annejan/tanmatsu-pinball 5b42897,
  `draw_letter()` in `components/pinball/engine/pb_machine.c`; on the badge).
- **An emulated 8086 instruction costs 470 to 550 ns** in Fake86 with code and
  data in PSRAM. The estimate from host instructions, 250 to 360 ns, was too
  low (annejan/tanmatsu-pinball 72118c0, NOTES.md; on the badge).
- **A DOS program that waits by polling can take most of the emulated
  instructions.** Count them by address first, then end the time slice at
  the polling call. Pinball Fantasies asks its sound driver some 250 times a
  frame; a stop after 8 rounds took it from 17,500 to 5,900 instructions a
  frame (annejan/tanmatsu-pinball 3b72009, `pb_loop_rounds` in
  `components/pinball/engine/pb_machine.c`; PC only).
  Two traps (6f16867, same file; PC only). A test for "it
  waits" must compare the flags with the registers: stopped between a test
  and its jump, only the flags tell that the wait is over, and without them
  Pinball Dreams lost whole frames with no other sign (`waiting()`). And a
  program can take the number of its idle rounds for chance: a fixed even
  number gave the same lowest bit in each frame, so vary it (`run_loop()`).
- **A console ROM may not say 50 or 60 Hz.** A Master System demo made for
  50 Hz loses step with its music at 60. When the player has not chosen,
  read it from the file name: "(PAL)", "(Europe)", "50Hz"
  (annejan/tanmatsu-picodrive 9c53804, `main/settings.c`,
  `settings_region_for_file()`; two "(PAL)" files ran at 50 Hz that way on the
  badge, 10be2a7, NOTES.md, "The set on the badge").
- **A line over the picture must fit the narrowest machine.** The Game Gear's
  picture holds 20 letters of an 8x8 font, and "Going on where you left" was cut at
  "you". The PC's tests compared the menu's pages and missed it; a picture of the
  panel showed it. Check the lengths at build time, or look at one picture of each
  machine (annejan/tanmatsu-picodrive 95bdcd8, NOTES.md, "The menu on the badge";
  on the badge).
- **Keep checks for rare hardware out of the CPU loop.** Two ways from the C64
  emulator (PC only). Tape pulses are known ahead, so the timer chip's own skip
  stops at the next one and takes it on its exact cycle; without a tape nothing
  is armed (badgeteam/tanmatsu-c64 `main/src/CIA.cpp`, `main/src/Datasette.cpp`,
  2d887fa). Cartridge banks go in the page table: a bank switch only rewrites the
  pointers of its pages, and I/O and unconnected pages stay null and take the
  slow way (`main/src/CPUC64.cpp`, `remapMemory()`, bfb74e3).
- **Give a second processor its own clock.** A 1541 drive runs at 1 MHz and a
  PAL C64 at 985,248 Hz: 19,950 cycles a frame for the drive, not 19,656. With one
  cycle for one, a fast loader's blocks came 1 % later than in VICE and long loads
  ended frames late (badgeteam/tanmatsu-c64 `emulateDriveCycles()`, e01c3c8; PC only).
- **Save state on leave, load it on start.** A battery save changes only at
  the game's save points, and players expect to resume. Check the core's
  state loader for pointers saved in the file: snes9x's `S9xLoadState`
  reads the SPC RAM through the `IAPU.RAM` pointer of the run that saved,
  a stale address in the next run; tanmatsu-snes copies the loader and
  reads into this run's `IAPU.RAM` (`port/snes_state.c:71-93`, da0ef6b; on
  the badge). Write states from an aligned buffer (`storage-memory.md`,
  "Read speed").

### A JIT on the P4: what was measured

tanmatsu-dosbox ran a spike before it used a JIT (annejan/tanmatsu-dosbox
`main/jitspike.c`, 3096d67; 2026-12-12, P4 revision 1.0, on the badge). Its
`t386` branch has since run tab5-pc's JIT on the badge (step 7 of "Engine
decision").

**The JIT engine carries a SVGA game that the interpreter cannot.** Pirates! Gold (640x480, DOS, its own extender):
DOSBox's interpreter gave 6.6 pictures a second with about 300 sound underruns in 10 s; the same files on a FreeDOS disk in
tiny386 gave 14 in the title and 4 to 7 in a duel, the game's own pace, with 80 underruns once in 340 s and 3.6 MB of
PSRAM free (tanmatsu-dosbox 0.3.0's source, debug build; on the badge, 2026-12-29). The intro still ran after
145 s on the badge and ended within 95 s on the PC, so take the times of a key script from the badge.

- **Code written at run time runs from PSRAM and from internal RAM, at its
  own address.** The buffer is `heap_caps_aligned_calloc(128, 1, n,
  MALLOC_CAP_SPIRAM)`. This holds for the template's configuration: built
  for revisions below 3, with `CONFIG_BOOTLOADER_REGION_PROTECTION_ENABLE=n`
  (Nicolai-Electronics/tanmatsu-template `sdkconfigs/tanmatsu`). No second,
  executable mapping was needed.
- **Publish new code with the cache operations, then `fence.i`.** Write
  back the L1 data cache and invalidate the L1 instruction cache for the
  range, each twice, inside `esp_cache_sync_ops_enter_critical_section()`;
  the recipe is from yejun/tab5-pc `firmware/tab5_386/src/t386_i386.c`.
  For 1 KB that took 1383 cycles on average and 2817 at worst.
  `esp_cache_msync()` twice (C2M, then M2C with `TYPE_INST`) took 4171.
  Neither ran stale code in 10000 rewrites. `fence.i` alone is not enough:
  the first call fetched zeros, an illegal instruction with MTVAL 0.
- **Never call the cache operations without the lock.** The P4 has one
  cache sync controller (`CACHE_SYNC_MAP`, `ADDR`, `SIZE`, `CTRL`).
  `esp_cache_msync()` holds a spinlock around every use (ESP-IDF v6.0.2
  `esp_mm/esp_cache_msync.c:36-68,137-154`), and the SD driver on the
  other core syncs its DMA buffers through it. A bare
  `cache_hal_writeback_addr()` can have its range overwritten by that
  call. For code that is loaded once, such as a plugin: `fence rw, rw`,
  `esp_cache_msync(area, size, DIR_C2M | TYPE_DATA)`, then `DIR_M2C |
  TYPE_INST`, then `fence.i`, with the size rounded up to 128
  (tanmatsu-dosbox `components/t386_loader/t386_loader.c`, a28cf5f, `t386`
  branch).
- **Keep the hot code well under the 256 KB L2 cache.** Instructions per
  cycle from PSRAM: 1.0 for loops up to 4 KB (the same as internal RAM),
  0.84 at 13 KB, 0.56 from 64 to 256 KB, 0.13 at 480 KB.
- **Size the translator's arena from the working set of a heavy program,
  not from a game.** An A1200 demo (Mesh) made about 600 translations a
  second with 1 to 2 arena flushes in 5 s; on the PC its working set was
  9292 blocks, 10.6 MB of RISC-V over 180 KB of distinct 68k code (94 bytes
  for each 68k instruction, of which the work itself is 19). With the
  arena at up to three regions of 2 MB: 30015 translations in place of
  122664 and 5 flushes in place of 71 on the PC; on the badge the heavy
  part went from 91.8 to 99.4% speed, and short sound blocks from 85 to 18
  in 5 s. Each flush left is a dip: all hot code is translated again at
  once. The cost: PSRAM free 6.3 to 2.2 MB (annejan/tanmatsu-amiga, patch 62,
  8da82fe, in 0.16.3; NOTES.md, 2026-12-23; a debug
  build on the badge, a save state and the CD32 not tested with it).
- **A larger code cache can be slower.** Pages of old translated code stay
  marked, and each CPU write beside that code takes the slow way. Another
  demo (Arte) did 26000 such writes a frame and fell to 62% speed, against
  82% with the small arena, which had hidden it by being wiped often. The
  rule that came of it: wipe before a new region when more than a million
  such writes were made since the last wipe. Found by counting per address
  range on the PC, confirmed by the badge's profile (11% of core 1 in that
  write path). After a speed change, measure a second program that is not
  the one the change was for (annejan/tanmatsu-amiga, 0.16.3, e7470d6; NOTES.md,
  2026-12-23; on the badge).

### The badge's P4 is revision 1: which instructions trap

Recompilers and vector code from others are often written for revision 3. A
probe app ran each instruction under a trap handler (tanmatsu-ps1 NOTES.md and `probe/`, 271c98d, not published; on the badge):

- **Zba, Zbb and Zbs trap** (cause 2, the instruction in mtval), all 26 that
  were tried. **Zcb works**, all 11, so a recompiler can keep those forms.
- With Zcb switched on, the assembler turns `sext.b`, `sext.h` and `zext.h`
  into the Zcb forms. A test of the Zbb forms needs `.option norvc` or `.word`.
- **PIE:** kernels for revision 3 gave the same results when they were only
  assembled with `_xespv2p1`; opcodes that a recompiler writes as numbers must
  be changed. `vadd.s16/u16/s32`, `vsub.u16` and `vmul.s16` saturate, `vsld.16`
  wraps. Of CFG only the bits 0x1f3 (rounding mode and others) can be written;
  the rest reads 0. More in the `tanmatsu` skill's `references/pie-simd.md`.
- **To survive a trap in a test app:** `-Wl,--wrap=xt_unhandled_exception`, set
  `frame->mepc` to a function that calls `longjmp`, and return. 23 traps in one
  run, and the app went on.
- **Generated code, cycles an instruction, at 360 MHz:** 1.15 up to 7 KB, 1.9
  to 2.8 at 27 to 109 KB, 8 to 21 at 437 to 875 KB, up to 32 with the other
  core busy. A random read from PSRAM takes 275 cycles, 300 beside a drawing
  core.

**A made-up load on the other core decides a verdict.** Random reads on core 0
made drawing in PSRAM on core 1 2.4 to 3.7 times slower, and the first verdict
was a no-go that the second run took back. Count the misses a frame of the real
program first (simulator or counter), time each access of the load, and log the
count. The hot set misses too: 96 KB beside a drawing core did not stay in L2,
and 1,000 wanted misses became 3,093 (the same source; on the badge).

### An estimate from PC instructions can be off by half, both ways

For Glest the renderer's x86 instructions, priced with the figures of two
sibling ports, gave 17 pictures a second and 12 at worst. The badge drew 39 and
30 (annejan/tanmatsu-glest NOTES.md, 4fef48b; on the badge). A multiplayer shooter of the id Tech 3 family went
the other way: 18 estimated with nobody in sight and 12 with six players, 12 and 8 on the badge. Near the bar such a figure
decides nothing.

**The badge logs of a finished sibling forecast better.** Fit the milliseconds of each core to the triangles and pixels of a
picture, and put in the new game's counts. For the same 16 scenes of that shooter this gave 11.6 and 8.4 pictures a second,
at worst 12% off. Some of that is luck, because the line missed the sibling's own readings by 25 ms (rms). Give the error with every such line:
leave each level out once and forecast it from the others. Three more rules:

- Load the new game's maps in the finished sibling port first. That measures its world before any port code.
- Look at the pictures of a speed test. A triangle list that is too short leaves ground out, and the level looks cheap.
- Compare the same thing. A forecast for a flying game was wrong by two mostly because it was made for another level (one note
  counted from 0) and an older build; the simulator itself was 1.3 times too slow. Run it again on what the badge
  ran before you look for a fault in the model.

**For a new renderer, a simulator gives more than the PC's count.** Descent 3
replays captured pictures through code from the badge's compiler in a RISC-V
simulator with caches, and fits the price of an instruction and a miss to code
that was timed on the badge before: 10.7% error (rms), 44% at worst. It put
the old way at 56 ms a picture and the new one at 31 to 32. It also prices a
cheaper look before anyone builds it: no lightmaps saved nothing, no faces under
16 pixels 1 ms, 320x192 in place of 400x240 9 ms (annejan/tanmatsu-descent3 2010815,
`tools/rv/`, NOTES.md). On the badge the new one, alone on its core,
then took 30.6 ms in one level, for other pictures of the same flight (c31b69c, "Badge
results, 23:47").
Later the whole engine ran in it: `diagnostics.md`, "The badge's own object files in
a simulator".

A whole engine runs in it too, when it has a null platform: 80 lines of system
calls (`tools/rvsys.c`). Little Big Adventure 2 gave instructions, cache misses,
unaligned accesses and stack in all 223 scenes before any port code. It showed
that software `double` was two thirds to four fifths of a turn, which an x86
count does not show (annejan/tanmatsu-lba2 18026af, `SCOUT.md`; PC only).
Fill the engine's own renderer interface with a small software renderer (375 lines for Forsaken's 50
functions), and the run prices game and drawing apart, picture by picture. How far that was off on the badge:
`diagnostics.md`, the same section.

**Before you choose a sibling's rasteriser, price it against a plain one on the same tour.** Compile it from
its own checkout behind the new engine's drawing calls: 56 lines for Descent 3's under Forsaken. It was
7 to 39 % cheaper in all eight levels where both ran the same tour. Medians of two different tours
(31 against 34 ms) had looked like nearly the same cost. The comparison is rough: Descent 3's file drew faces that add
light as half-transparent ones (annejan/tanmatsu-forsaken 9032019, `host/d3ras.cpp`, `SCOUT.md`, "Speed"; simulator only).

For flat shapes made of triangles, join the triangles of one colour to outlines on the PC first:
an edge that two of them share goes away. The work then follows the rows that true edges cross,
not the triangles, and signed areas summed along a row give smooth edges without a sort
(annejan/tanmatsu-masagin `tools/pack.py`, `main/raster.c`, `SCOUT.md`).

**Write down the bar before the measurement, with the action for each outcome.**
For Descent 3: 20 pictures a second is worth playing, under 15 is a stop, between
them one more round on core 0. Level 8 made 18.4, and the next step was already
decided (annejan/tanmatsu-descent3 c31b69c, NOTES.md; on the badge).

**A build that measures is not one that plays. List what it leaves out when you
make it.** Descent 3's lacked the scripts of all but two levels, the menus at
640x480, lines and small views, and had cut game files (same NOTES.md, "The play
build"; PC only).

## Prior art: other people's ports on the P4

Before you pick, look for someone who already put the engine on an ESP32-P4.
`other-ports.md` has the list. The ones closest to this skill's games:

| Engine | Port | What it shows |
|---|---|---|
| Doom (PrBoom) | nullislandspace/tanmatsu-tadoom, on the badge | A playable Doom with OPL2 music from the WAD's GENMIDI bank. Vendored and edited in place, old BSP, no frame rate recorded. |
| Duke Nukem 3D (Chocolate Duke3D) | raoulh/esp_duke, Waveshare P4 boards | The same upstream as tanmatsu-duke3d, with 338 commits: about 20 fps at 640x480; at 320x200 it measured 54 in one test and about 30 after a change that forced a full redraw (`diagnostics.md`). |
| Quake (quakegeneric) | espressif/esp32-quake | 512x300, "20-25fps" on the P4 EV board; a CD-music player that streams the GOG release's cue/bin image. |
| Quake 2 (quake2generic) | alexkid77/ESP32_QUAKE2 | 320x240, about 25 fps by a code comment; 7 MB hunk in PSRAM. |
| OpenLara | alexkid77/openlara_esp32p4 | A second OpenLara; its sdkconfig records a failure mode of the default malloc threshold (`storage-memory.md`). |
| ScummVM | espressif/esp32-scummvm; fiedoruk/tab5adv | Espressif's backend for the P4. tab5adv's ScummVM, built with only the engines its game list needs, is 8,263,232 bytes (`site/releases/v0.3.0-rc3/source/BUILD.json`): four times the badge's app limit. tanmatsu-scummvm fits by putting each engine in a plugin file on the card: the app is 2,915,648 bytes (45 pages) and 18 plugins are 5.96 MB, for about 40 games on 15 engines tested on the badge (29b6eb8, `metadata/metadata.json`; v0.6.0). |
| OpenJazz | daandobber/openjazzfortanmatsu, on the badge | A real SDL3 library on the badge (above, step 4). |

**Running the DOS game under emulation does not replace a source port.**
tab5-pc's x86 emulator, tiny386 with a faster interpreter in front and a JIT
to RISC-V, runs like an early-90s 486, 20-30 million simple instructions a
second. All these numbers are from a Tab5, not from the badge. A ray-caster
ran at 42-46 fps (1.3.0). In version 1.8.0 one 3D game under a DOS extender
ran its time demo at 5.7 fps, and another 3D game at about 7; 1.9.0 is
faster again (yejun/tab5-pc `README.md:296-302`, `CHANGELOG.md:55-58,321`,
section 1.9.0). Plain tiny386 manages about 1.5 MIPS
(winitboonkliang/windows95-esp32p4 `README.md:350-356`).
Emulation suits real-mode 2D games; a Build- or Quake-era game needs its
source.

## Licence checks

Do these before the first commit. A licence change after publication cost
OpenLara a commit and a release (tanmatsu-lara: b1bec55, then tag v0.1.1).

| Check | Rule | Example |
|---|---|---|
| Engine licence | The port's own code takes the engine's licence by default. Where the choice is free, MIT is preferred for Tanmatsu code: an engine without a licence, an engine under a permissive one, and tools, demos and shared parts that a sibling will copy. The human may change their own files from GPL to MIT when an app needs that, after a check that nobody else's code is in them; a passage from GPL code by others keeps its licence or is written again. | OpenLara: published as MIT, moved to BSD-2-Clause like the engine. Red Alert: corrected to GPL-3.0-or-later "(not -only), like Vanilla Conquer" in the second commit (41e2718). |
| Extra terms on the engine | Copy them into `LICENSES/` as a `LicenseRef-` file and name them in the SPDX expression. | Red Alert: `LicenseRef-EA-GPL-Section-7`. Descent: `GPL-3.0-only AND LicenseRef-Parallax`. |
| Non-free engine terms | Ask the human whether the release is non-commercial. Ship the licence text even when upstream does not. | The BUILD licence allows distribution free of charge only, and wants its text and a notice in the archive. Chocolate Duke3D ships no copy of it; the port adds `LICENSES/LicenseRef-BUILD.txt` (tanmatsu-duke3d, 9bae467). The Parallax licence allows non-commercial use only. |
| GPL with non-free terms | Do not decide this. Tell the human before the release. | Whether GPL code and BUILD-licensed code may be distributed together in one binary is a question for the human. It applies to every Build engine port. |
| Bundled libraries | Read the header of every bundled library. Drop or replace one that does not match the licence the human wants. | OpenLara bundles an LGPL-2.1 minimp3. The port left it out, so MP3 music was off until dr_mp3 (Unlicense or MIT-0) went in (tanmatsu-lara: components/openlara/CMakeLists.txt, 926b97a). |
| Libraries the port adds | They can raise the licence of the whole app. | libADLMIDI is GPL-3.0-or-later. Duke3D and Shadow Warrior game code is GPL-2.0-or-later, so the app as a whole is GPL-3.0-or-later (both READMEs). |
| A game library whose licence does not go with the engine's | It can stay out of the app: an overlay on the SD card that the app loads. Whether that is enough for both licences is the human's call. | Half-Life's hlsdk server and client need only the C library, the maths library and the C++ runtime from the app; `valve.ovl` is 949,264 bytes on the card and 1,234,400 in PSRAM, after tanmatsu-scummvm's plugins (annejan/tanmatsu-halflife ed6ef94, `components/xash3d/overlay/`; on the badge, build 12). |
| Files copied from a sibling port or from ESP-IDF | They keep their licence. Record it. | Duke3D lists `port/display.c` as MIT and `port/sdlog.c` as BSD-2-Clause inside a GPL app (README table, and the SPDX header of each file). Descent's patched copy of ESP-IDF's PPA driver is Apache-2.0 (tanmatsu-descent: LICENSES/Apache-2.0.txt). Apache-2.0 code such as this `esp_driver_ppa` copy cannot be combined with a GPL-2.0-only engine. Check the engine headers for "or later" first. At 320x200 a CPU palette loop avoids the copy: Duke3D reaches about 45 frames a second with one (tanmatsu-duke3d: components/duke3d/port/sdl12_video.c, `convert()`). |
| An upstream under a licence the sibling files do not fit | Check the licence of each sibling file before you plan to copy it: many are GPL-3.0-or-later (tanmatsu-supaplex `port/`, tanmatsu-descent `crashlog.c`), some MIT (tanmatsu-duke3d `port/display.c`, tanmatsu-devilutionx `panel_refresh.c`). A GPL file cannot go into an app under another licence unless its author relicenses it: the port kit's `tpk_crashlog`, `tpk_profiler` and `tpk_audio_ring` went from GPL-3.0-or-later to MIT that way, after a check that their author was the only one and that no line came from an engine (annejan/tanmatsu-port-kit 2dd8dd4, 2026-12-20). Then check every bundled library of upstream too. | DevilutionX is under the Sustainable Use License, so tanmatsu-devilutionx could not take the GPL shims as they were; and DevilutionX 1.5.5 links the GPL-2 libmpq. |
| An upstream with no licence at all | Read upstream's README on its licence before you offer the human the choice to publish, and tell the human what it says. No GPL code can be linked into a binary that is given away: check the licence of every sibling file. The port kit is free of GPL code from 2dd8dd4 on, so its crash record, profiler and sound ring can come along. To publish is the human's decision. | wipEout Rewrite: "There is none", the code "may or may not be based on" a source that leaked in 2022, and no commercial release. The port took tanmatsu-lara's crash record (BSD-2-Clause) and no profiler, because the kit's three were GPL-3.0-or-later then (kit 1c01064). The human chose to publish and wrote to the author (annejan/tanmatsu-wipeout-rewrite NOTES.md, "The human's answers", 2026-12-19). REminiscence (Flashback) has no licence file, and its README and source files give no permission (annejan/tanmatsu-flashback f6a9a15, `SCOUT.md`). |
| A licence at the head of most files says nothing about the others | List the files without one, and look at each `.h` beside its `.cpp`. Leave out what is not clear and write a small file of your own | Handy: 17 files carry the zlib text; Blip_Buffer.cpp is LGPL and its header says nothing, Stereo_Buffer.h is GPL, and five files say nothing (annejan/tanmatsu-lynx v0.1.0, NOTES.md, "Licences first") |
| One file can decide the licence of the whole app | Look at every file that is linked, not at the README: `ninja -t deps` lists what a build really read. A platform file with another licence can be replaced. | Neverball's `share/ease.c` is GPL-3.0, so the app is too (tanmatsu-neverball 22c3991, `SCOUT.md`, not published). Abuse's platform files were replaced, and the list proved it (annejan/tanmatsu-abuse b98888a, NOTES.md; PC only). SuperTux is GPL-2.0-or-later, but the header of its `lispreader.cpp` says LGPL (annejan/tanmatsu-supertux 27d572d, `REUSE.toml`). |
| Game data and names | No data in the repository or the app binary. Add a trademark line to the README. Freeware data that upstream distributes may come along in the app repository package. | All six READMEs. Supaplex's package brings the freeware data (tanmatsu-supaplex be569d4). When the authors' archive has no licence text, look for a distribution's package of the data alone, and name it as the source: Debian's `tuxracer-data` states the GPL in `debian/copyright` (annejan/tanmatsu-tuxracer 2fd2745, `metadata/SOURCES.txt`). Read the licence inside the data package too, not only what the source release says of the data. For Glest the two differ: the source release 3.2.2 puts the data under CC BY-SA 3.0, but `docs/license.txt` in the data package 3.2.1 says "All rights reserved" and allows free redistribution with the notices kept, without a word on changed data. The question is open; show the human both texts before converted data is published (annejan/tanmatsu-glest ffd9712, `LICENSE`). |
| "The whole game is GPL" | No proof for its sounds and music. Read the texts in the modules (instrument names) and the tags of the WAV files, find the commit that brought each file by its git hash, and read the project's later AUTHORS: SuperTux 0.1.3 had a tune with samples from a commercial CD and 18 sounds with no terms, and the team had replaced them itself later (annejan/tanmatsu-supertux `data/README.md`). In Liquid War 5.6.6, a GPL game, 20 of 22 sounds say "1993 Interactive Publishing Corporation. All rights reserved." inside the file, so the port makes its own (annejan/tanmatsu-liquidwar 22da675, NOTES.md). |

REUSE layout, SPDX headers and the app metadata belong to the release step
and are not repeated here.

**Two packages of one game, two licences for the data.** Fetch the later
version's installer too (unpack it, do not run it) and compare dates and bytes.
Look whether a fork ships the same bytes, under which of the two licences, and
in which section Debian has each. For Glest the older notice says nothing
about changed copies; the source release two months later names the
data and puts it under CC BY-SA 3.0. The owner decides, with both texts in
front of them. Put the licence, the older notice and the list of changes into
the data file itself: it travels without the repository (annejan/tanmatsu-glest NOTES.md, 4fef48b).

**A LÖVE 11 game needs Lua 5.1.** Its scripts may give `%d` a fraction, which is an
error from Lua 5.3 on. A small game needs a small layer: ReCurse, 261 lines of Lua,
runs unchanged from the card on 15 calls of `love`, about 1,100 lines of C. LÖVE's
print and image calls scale to the panel; draw the text at the panel's own
size (tanmatsu-recurse 4e9830d, not published; PC only).

## Build natively first

Build the engine on the PC with the options the badge will use, before any
ESP-IDF work. Descent's native build worked at +6. Red Alert's took about 1
minute (CMake, with OpenAL and the second game switched off).

For the fit check, do not trust the whole process's heap on a host where
SDL 2 is sdl2-compat: SDL 3 and X11 allocate about 40 MB of their own.
Count only the allocations whose near callers are in the game binary
(annejan/tanmatsu-homm2 `tools/host/gamemalloc.c`, 6244213; on the PC).

1. Switch off OpenGL, the mixer library, the editor and every optional
   library. Descent's final line:

   ```
   scons d1x=1 d2x=0 opengl=0 sdl2=0 sdlmixer=0 sdlimage=0 use_udp=1 \
       use_tracker=0 editor=0 adlmidi=none screenshot=none
   ```
2. Keep what the build gives:
   - the exact source list (Descent: 208 object files) and the flags;
   - the generated config header, to adapt by hand (tanmatsu-descent:
     components/dxx/port/dxxsconf.h);
   - the list of undefined platform symbols, from `nm -D --undefined-only`;
   - `size` of the binary (Red Alert: text 1863746, data 32984, bss 766504
     bytes on x86-64; a rough guide for the 2 MB limit and for RAM).
3. Run a headless smoke test with free data. Descent used the shareware
   files that upstream's install text links to.

   ```
   SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ./d1x-rebirth -hogdir <data>
   ```

   A game can ignore `$HOME` and write in your real home folder: Tux Racer
   asks `getpwuid()`. Look for that call and replace it before the first run
   (`game_config.c`; annejan/tanmatsu-tuxracer eb77ec4, `scout/harness.c`; PC only).

   An engine without SDL that has null or stub drivers: link those drivers
   for the host smoke test. Code that is not 64-bit clean: build with `-m32`
   (needs `gcc-multilib`), or use only the `-fsyntax-only` check below.
4. Measure the memory in a level, not at the menu: peak RSS and the heap
   and anonymous lines of `/proc/<pid>/smaps`, with a start-level option
   and `SDL_VIDEODRIVER=dummy`, a number in a minute (KeeperFX: 98 MB of
   heap, 79 MB anonymous, peak 227 MB). Traps: the desktop GL stack adds
   to the heap, the game may refuse the dummy driver, and on Wayland SDL2
   opens on the real screen even with `DISPLAY` on Xvfb: set
   `SDL_VIDEODRIVER=x11` there (`import -window root` takes screenshots;
   with SDL's OpenGL renderer they are black) (tanmatsu-keeperfx and
   tanmatsu-fallout NOTES.md).
   An engine that sizes its caches from the machine's memory shows a false
   heap: Little Big Adventure 2 took 23.7 MB on the PC and 13.4 when it was told
   that it has 32 MB. Wrap `sysinfo()` (annejan/tanmatsu-lba2 18026af, `tools/hook.c`;
   PC only).

What Descent's native build and smoke test showed by +8, before any cross
build:

| Finding | Result |
|---|---|
| `sdl2=1 opengl=0` fails at configure | The software renderer exists on SDL 1.2 only. The port has an SDL 1.2 shim. |
| `use_udp=0` does not compile | UDP stays on; lwIP has the sockets. |
| The link fails: `gr_palette_load` is declared `const` and defined without | A patched copy of `gr.cpp` (tanmatsu-descent: components/dxx/CMakeLists.txt, `dxx_patched_copy()`). |
| `sdlimage=0` also switches off the PCX title pictures | A small PCX reader in the shim (tanmatsu-descent: components/dxx/port/sdl12_image.c, `IMG_LoadPCX_RW()`). |
| The engine throws and catches C++ exceptions | `CONFIG_COMPILER_CXX_EXCEPTIONS=y` (tanmatsu-descent: sdkconfigs/tanmatsu). |

The cheap form is to compile every upstream file with the target compiler
and `-fsyntax-only`. One Shadow Warrior reader did this for 72 game files and
8 library files before any port code existed. Old 32-bit code can fail as a
64-bit host binary: one reader report says Chocolate Duke3D keeps pointers in
32-bit integers, which blocks a 64-bit host test and does no harm on the
32-bit badge.

For code size, compile every upstream file with the badge's compiler and
sum `riscv32-esp-elf-size -t` over the objects: an upper bound in minutes,
without the engine's dependencies. For C++ it is far too high: OpenXcom's
objects sum to 3.83 MB of text, a trial link with
`-nostartfiles -Wl,--gc-sections,-e,main,--unresolved-symbols=ignore-all`
gives 2.43 MB (tanmatsu-xcom and tanmatsu-keeperfx NOTES.md).

For a 3D engine, count the triangles of the world apart from the fixed
ones. Of OpenRW's 35 to 56 thousand a frame (the median of its benchmark
flight, at draw distances 0.3 to 1.0), about 33 thousand were the water
grid and the sky (tanmatsu-gta NOTES.md, `host/openrw-render-stats.patch`;
host).

Measure a whole tour, not only the start and one town. Exult (Ultima VII)
held 14.7 MB in Britain; a scripted teleport tour of 81 places took it to
27.5 MB and named the block that grows, the terrain tables. A patch for them
gave 21.3 MB (annejan/tanmatsu-ultima7 44f9f4a, `SCOUT.md`; PC only).
The same holds for speed. Descent 3's largest level costs 3.6 times the
instructions of its first (19.0 against 5.2 million a frame, median), and the
first scout had called the CPU side "not a problem" from level 1 alone. An
effect needs a light and a heavy level too: Tux Racer's reflection on ice cost
0.5 million instructions a frame on a snow course and 9.6 on an ice course, as
a second pass; done another way it cost a tenth (`symptoms/6-slow.md`). So a
costly effect in a scout is a question about the method, not yet a cut
(tanmatsu-descent3 1de3c16 and annejan/tanmatsu-tuxracer eb77ec4, `SCOUT.md`; PC only).

RSS can say too little as well: it leaves out pages that were never touched,
and the badge has no such pages. Descent 3 showed 64 MB of anonymous RSS where
heap and static data in a 32-bit build are 71 to 79 MB. Count those two
(annejan/tanmatsu-descent3 1de3c16, `SCOUT.md`; PC only).

To count the heap of the engine alone in a 32-bit build, link it with
`-Wl,--wrap=malloc,--wrap=calloc,--wrap=realloc,--wrap=free
-static-libstdc++`: SDL and X11, in shared libraries, are then not counted.
Defining `malloc` and its family in the program works as well; leave out
blocks whose caller is in SDL, and keep each block's call stack for a heap
sorted by caller (annejan/tanmatsu-descent3 1de3c16, `renderer/scout_heap.cpp` in
`patches/`, `tools/build32.sh`; PC only).
Without a 32-bit callgrind on the host, a SIGPROF handler that calls
`backtrace()` in the same hook gives a profile
(annejan/tanmatsu-ultima7 44f9f4a, `scout/link-hook.sh`, `scout/hook/scout_hook.cc`; PC only).
In the port's own 32-bit build `backtrace()` crashed inside the signal: follow
the frame pointers there (`-fno-omit-frame-pointer`), and block SIGPROF in the
audio thread, or it is in the profile (0a1efe0, `tools/host/pc_sys.cc`, `pc_audio.cc`; PC only).

Switch fades off before you measure a load. A fade that draws as fast as it
can looks like load cost: Exult's load fell from 5,700 to 480 million
instructions with `disable_fades` (annejan/tanmatsu-ultima7 44f9f4a, `NOTES.md`; PC only).
Skip the films too. With the intro in it a start was 43,900 million
instructions, without it 954 million: a film and a fade draw as often as the
PC can (annejan/tanmatsu-ultima7 af6bda4, `tools/host/run.py`; PC only).

A GOG installer can hold several languages under the same file names. List
them with `innoextract --list-languages` and choose one with `--language`
(Eye of the Beholder II 1.1, tanmatsu-scummvm, the port's notes, not published).

An engine that was rebuilt from a later game of a series can have that game's numbers in the first one, and nothing
crashes: in Alone in the Dark a car stopped on the road and a closed page came back. Compare each number with the first
game's own program. Without a debugger: `objdump -D -b binary -m i8086 -M intel --adjust-vma=<offset>` on a piece of the
16-bit program, after a search for the constant's bytes (`3d 2c 01` is `cmp ax,300`) (annejan/tanmatsu-aitd v0.1.0,
`components/aitd/patches/0004-track-distance.patch`, `0008-found.patch`; PC only).

Two installers of one game can differ in content. POSTAL's Windows package has two levels, a season mode and 20 MB of
sounds more than the Linux one. Compare by MD5 before you choose the files for the card (annejan/tanmatsu-postal v0.1.0 NOTES.md; PC only).

Read the heads of the single files of a released source as well: some can have another owner than the release. Aliens
versus Predator has three such files, which the port leaves out (annejan/tanmatsu-avp v0.1.0 `LICENSE`).

## Worked examples

| Port | Upstream engine | Why this engine | Rejected, and the reason given |
|---|---|---|---|
| Tomb Raider | OpenLara, full engine with `gapi/sw.h` | Software rasterizer in the tree, used upstream for weak handhelds and an SDL3 desktop build. Reads the original levels. | `src/fixed`, the GBA engine: first pick, dropped at +6. The GL backends: no GPU. |
| Red Alert | Vanilla Conquer, target `vanillara` | The original 1996 source, made portable. Backends are separate files. | OpenRA: .NET, OpenGL, hundreds of MB of RAM. |
| System Shock | Shockolate | The portable continuation of the released source. Cloned in the first minute. | No other engine was discussed. The Enhanced Edition data was not used: it belongs to another engine (the session's finding). |
| Descent | DXX-Rebirth, Descent 1 only | Current GCC, software renderer, platform behind SDL and PhysicsFS. | The 1997 source: DOS code with assembly. Rebirth on SDL2: no software renderer. |
| Duke Nukem 3D | Chocolate Duke3D | Plain C, software renderer only, SDL 1.2 like the Descent shim. | An SDL2 fork: does not match the shim. JFDuke3D: kept as fallback. An older ESP32 port: old ESP-IDF, used as prior art only. (All from one reader report; none was built.) |
| Shadow Warrior | JFShadowWarrior with jfbuild, jfaudiolib, jfmact | None recorded: cloned at +1. It builds with `USE_POLYMOST`, `USE_OPENGL` and `USE_ASM` off, and has one platform file. | None recorded. |
| Supaplex | OpenSupaplex, a reimplementation in C, unchanged as a submodule | Freeware data in upstream's repository; C on SDL 2 or SDL 1.2, already built for PSP, Nintendo DS, 3DS, Wii and more (upstream README); 320x200 (the session's reasons). | Worms, asked for first: OpenWA is unfinished Rust, FreeWorms is C# on MonoGame (the session's reasons). |

| Port | Renderer and picture | Standard | Dependency, and what replaced it | Licence of the app |
|---|---|---|---|---|
| Tomb Raider | Software, RGB565, 8-bit texture tiles. 400x240 scaled 2x; 800x480 on a key. | C++, the ESP-IDF default standard, no exceptions, no RTTI. The engine is one translation unit. | SDL is only in upstream's platform files: not vendored; one new platform file. minimp3: dr_mp3. | BSD-2-Clause |
| Red Alert | Software, 8-bit, fixed 640x400, scaled by 1.1875. | `gnu++17` | SDL2: built with `SDL_BUILD` and `SDL2_BUILD`, own video and keyboard backends, a small `shim/SDL.h`. OpenAL: own `port/minial.cpp` behind `shim/al.h`; upstream's OpenAL sound files build unchanged. | GPL-3.0-or-later with the EA section 7 terms |
| System Shock | Software, 8-bit, 320x200 or 640x480; the badge runs 640x480. OpenGL file left out. | C and C++ at the ESP-IDF default, `-fpermissive` for C. Upstream asks for C99 and C++11. | SDL2 and SDL2_mixer: `shim/SDL.h`, `shim/SDL_mixer.h`, `port/sdl_*.c`. Bundled libADLMIDI: a shared `components/adlmidi`. | GPL-3.0-or-later |
| Descent | Software, 8-bit, 320x200 to 800x480 (default 800x480). | `gnu++23`, C++ exceptions on. | SDL 1.2: sdl12-compat headers, `port/sdl12_*.c`. SDL_image: a PCX reader. SDL_mixer: off, music through libADLMIDI. PhysicsFS: built unchanged as a component. | GPL-3.0 with the Parallax licence (engine); port code GPL-3.0-or-later |
| Duke Nukem 3D | Software, 8-bit, 320x200 (default) to 640x480. | `gnu17`: the code has its own `true` and `false` and old-style declarations that C23 rejects. | SDL 1.2: sdl12-compat headers, `port/sdl12_*.c`. SDL_mixer: own sound driver and libADLMIDI. Network: upstream's single-player stand-ins. | GPL-3.0-or-later and the BUILD licence |
| Shadow Warrior | Software, 8-bit, 320x200 (default) to 800x480. | `gnu17`, for the same reason. | SDL2: `sdlayer2.c` replaced by `port/sw_layer.c` and `port/sw_input.c`, no shim. Audio driver, MIDI and CD music: `port/sw_audio.c`, `sw_music.c`, `sw_cd.c`. kplib: patched out (250 KB of static buffers). | GPL-3.0-or-later and the BUILD licence |
| Supaplex | Software, 8-bit, 320x200. | C at the ESP-IDF default. Upstream's files build with `-fsigned-char`: x86 is upstream's reference, and `char` is unsigned on RISC-V (tanmatsu-supaplex: components/opensupaplex/CMakeLists.txt). | SDL: a 16-line `shim/SDL.h` and `port/sp_*.c` in place of upstream's SDL layer. XM music: libxmp-lite 4.7.4. | GPL-3.0-only (engine); port code GPL-3.0-or-later; libxmp MIT |

## Signs that a candidate will not fit

- No source and no reimplementation in C or C++.
- The only implementation needs .NET, Java or another runtime. The Sims was
  asked for and turned down at once: the reimplementations found are C# on a
  GPU framework, and the original asked for 32 MB of RAM, which is all the
  PSRAM there is (the session's web search; not checked again).
- The engine loads the whole world at the start. OpenRW places every map
  instance at a new game and loads its model, textures and collision mesh:
  135.8 MB of engine heap on the host. Getting under 32 MB needs a
  streamer, which is an engine change, not platform glue (annejan/tanmatsu-gta
  NOTES.md, heaptrack of `rwgame -t`; `rwengine/src/engine/GameWorld.cpp`,
  `placeItems`).
- OpenGL is the only renderer, and no weak-console backend exists. The
  exception is a fixed-function GL 1.1 renderer on a software GL of your
  own ("Hard signs", Quake III).
- The original minimum is 32 MB of RAM or more, or a 3D card.
- The engine with the options the badge needs is far over 2 MB of code.
- The game is only playable at the full 800x480 and at more than about 15
  frames a second. None of the six measured more there: Descent 15, Shadow Warrior
  14, OpenLara 10.
- A hot loop that cannot leave `double`.
- The engine was written for a GPU and a PC's memory, however clean its
  renderer boundary. Flametal (Dungeon Keeper II, nasedkinpv/Flametal at
  2026-12-24) was scouted on the PC with the game's files and turned down
  for now: a level holds 240 to 330 MB (the mesh and texture archives are
  read whole, every texture kept as BGRA8), and composing a frame costs 28
  to 131 million host instructions before a pixel is drawn. Its simulation
  alone would fit: 3 to 4 million instructions a tick at 20 Hz, under 10 MB,
  2.0 MB of RV32 code. Three measurements decided it, each taken headless
  in an hour: peak RSS with a level loaded, instructions a frame
  (callgrind), and triangles a frame (tanmatsu-dk2 `SCOUT.md`, 890989b, not
  published; PC only, the P4 figures are estimates).
- Grim Fandango in ScummVM (`grim` engine, TinyGL software renderer) was a
  no-go twice before it was a go on memory (annejan/tanmatsu-grim SCOUT.md 07cfa35;
  the peaks are from the PC). Peak heap in a
  32-bit build at 320x240, over 19 sets and 10 later scenes: 39.25 MB with
  the first cuts, 29.19 after six more, 24.21 with packed draw calls, 22.65
  with the subtitle text left on the card. The limit is 25.2 MB, from one old
  badge reading. What gave most: packed draw calls 5.0 MB, no raw file cache
  up to 4.7, the renderer flushed at a set change up to 2.3, packed keyframes
  1.9, subtitles 1.6. The uncut peak counts too: a save took 4.4 MB more
  until it was written in pieces. **First badge test** (annejan/tanmatsu-grim d7ae643):
  27.07 MB free for the engine and 19.15 used at most, so memory fits; the
  casino runs at 3.9 to 4.3 pictures a second in a debug build, where the
  scout had estimated 8.5. Build 8, with single-precision maths and fewer
  heap calls, makes 5.4 to 6.6 turns a second at the docks and 12.3 in the
  set `mo.set` on one thread (annejan/tanmatsu-grim ba8028d, NOTES.md "Second badge
  test"; on the badge). Build 14 on one thread: docks 7.4 standing and 8.5
  walking, casino 8.7 and 10.5 (b394506, "Fifth badge test"; one run). Open: a
  slow growth over a long game.
- **What went wrong in those two no-gos**: the first figures were guesses
  (a 32-bit build saved 3.5 to 4 MB, not the 40 % assumed), and the room was
  taken from another port's notes. Before a no-go on memory: measure in a
  `-m32` build, take the badge's free PSRAM from the port that would host
  the engine, and list the largest blocks by name. The ones that nobody has
  tried to cut are the answer. The Remastered data runs in the classic
  640x480 path with 16 changed lines, without its cutscenes and menus.
- **A no-go on memory is a question when the memory is tables and copies.**
  Descent 3 (DescentDevelopers/Descent3, OpenGL 3.2 only) was turned down on
  its first scout: 64 MB in level 1, 77 to 93 MB in later ones. A day of cuts
  inside the engine then took heap and static data from 79 and 117 MB (levels
  1 and 8, the peak with a save and a load) to 17.6 and 22.7, and all 17
  levels fit in 23.5 MB, each toured by script. Textures at half size are the
  one cut that a player can see. So sort the heap by call stack and judge what
  it is, not how much it is; how the cuts were made is in `storage-memory.md`,
  "Cutting an engine that holds everything". Open is now the speed: 105 to
  129 ms a frame in level 8 before a pixel is drawn (estimate). A GL engine
  without a null renderer still counts headless: stub its GL entry points (71
  there, a 223-line patch) and run with SDL's dummy video driver
  (annejan/tanmatsu-descent3 1de3c16, `SCOUT.md`, `results/cuts.tsv`;
  PC only).
- `int32_t` is `long` on `riscv32-esp-elf`: code with `std::max(int32_t,
  int)` and the like does not compile (66 files in Flametal). Count those
  in a trial RV32 build before the port is promised (same source).
- The data that the engine reads cannot be bought or downloaded legally today.
- The licence forbids what the human wants to do with the port.
- The engine's state struct times its limit constants is past the PSRAM.
  Read `sizeof` and the limits before any build: in OpenRCT2
  `kMaxEntities = 65535` times a 512-byte union and a map limit of 1001
  gave the verdict in ten minutes of reading; the one-hour build only
  confirmed it. A `-O0 -g` compile of one probe file and
  `gdb -batch -ex 'p sizeof(T)'` gives the sizes without a full build
  (annejan/tanmatsu-rct `SCOUT.md`, ed100e2; PC only).
- A code-size scout needs no cross build: compile every source file to an
  RV32 object with the host's library headers borrowed into one include
  folder, then one trial link with
  `--gc-sections,-e,main,--unresolved-symbols=ignore-all`, and `int32_t`
  forced to `int` (`-U__INT32_TYPE__ -D__INT32_TYPE__=int`). 629 of 635
  files of OpenRCT2 compiled that way in 25 minutes on one core
  (annejan/tanmatsu-rct `scout/rv32-objects.sh`, ed100e2).
- Game data, RollerCoaster Tycoon: GOG's RCT Classic unpacks with
  `innoextract` to an `Assets` folder, and OpenRCT2 takes it as base data
  when `game_path` in `config.ini` names the folder above `Assets`
  (`openrct2-cli set-rct2` refuses it). It also needs its own `objects.zip`
  or every scenario fails with "Object not found" (same source).

- Game data notes. A GOG installer for Linux (`gog_*.sh`, makeself) is a
  zip archive after the script: `unzip -q installer.sh -d dir` opens it
  without running it (unzip warns and returns 1); the game is in
  `data/noarch/data` (tanmatsu-fodder scout, not published). Python's
  `zipfile` reads a member of 4 GB as a stream, without unpacking it, when the
  pieces are taken in the order of the data (tanmatsu-scummvm `tools/pak.py`,
  87d81a8, not published; PC only). Descent II needs less
  texture RAM than Descent 1, not more: a 2.4 MB cache paged from one
  `.pig` per level set (`PIGGY_BUFFER_SIZE`), where Descent 1 loads the
  whole `.pig`; its sounds are the big part (`descent2.s22` is 5.16 MB in
  RAM, `-sound11k` halves it) (annejan/tanmatsu-descent2 `SCOUT.md`, e387649;
  PC only).

- Hexen II (Hammer of Thyrion, uhexen2 aa259cf) is a go: its software
  renderer at 400x240 gives 29.5 fps in a recorded walk through Blackmarsh,
  22 fps standing at its start and 72 fps in the menu, with a 20 MB engine
  heap and 7.8 MB of PSRAM left; the PC ran the same demo 21 times faster
  (616.8 fps, one x86-64 core). Game data: it accepts the Steam and GOG
  files as they are, knows the 1.11 PAK files by file count, directory CRC
  and size, and stops for 1.03 or for `pak0.pak` alone; the 1.11 game code
  is beside the PAK files (`progs.dat`, `progs2.dat`, `strings.txt`)
  (annejan/tanmatsu-hexen2 NOTES.md builds 1 and 2, b1e0d3c; on the badge).

## An old release of a modern rewrite

A modern rewrite with raised limits may have an old release that still has
the game's own limits, and the changelog names it. OpenRCT2 `develop`
needs 158 MB of heap; `v0.3.5.1`, the last release that writes the original
SV6 park file (10,000 entities, 256x256 map, 255 rides), needs 53 MB
unchanged and 17 MB with the sprites left on the card. Find the tag with
`grep -n "limit\|file format" distribution/changelog.txt`, then check
`sizeof` and the limit constants in that tag. On the badge, Forest
Frontiers loads with 7.9 MB of PSRAM free and draws 31.5 pictures a second;
the load takes 141 s and nobody has played it (annejan/tanmatsu-rct `SCOUT.md`,
NOTES.md run 5, 2459b9e; on the badge).

SuperTux is the same case with drawing: 0.1.3 of 2005 still draws with SDL 1.2
blits. In a scout those took 6 to 14 million PC instructions a picture at
640x480; a renderer of the port's own (RGB565 sprites as spans, a display list,
strips on both cores) takes 1.05 to 3.67 at 800x480. The engine takes its width
from the screen nearly everywhere, so the picture is 1:1 with 25 tiles across
in place of 20. Peak heap 9.1 MB in a 32-bit build (annejan/tanmatsu-supertux 27d572d, NOTES.md; PC only). On the badge it
makes 60 pictures a second (`other-ports.md`).

For Glest the scout took 3.2.2 of 2009, the last of the original line, and not
its successor MegaGlest 3.13.0: 49,205 lines of code against 206,354, fewer
libraries, and 111 MB of data against 726 MB (of MegaGlest 3.6.0.3, with its
archive). MegaGlest was not built or measured (tanmatsu-open-games-scout
584b0d9, `SCOUT.md`, not published; PC only).

- Before a sprite cache is designed, log which sprites one drawn view
  touches: one line in the engine's "get sprite" function that writes index
  and size, views across the map, the sum of the unique bytes. RCT2: 78 KB
  to 1 MB a view, of 16.5 MB plus 20 to 64 MB loaded, so a 2 MB ring with
  the pixels read from the card is enough (`scout/sprite-sweep.sh`; on the
  badge).
- `strace -f -e trace=openat` of a headless load and one drawn view gives
  the smallest data set a game needs: 604 files and 36.5 MB of RCT
  Classic's 357 MB for one park, 17 MB packed, 4 minutes over badgelink
  (`tools/make-data.py`; on the badge).
- A dependency cut as "not needed" may be needed by one data file: libzip
  and libpng were stubs, and one object of that park is a zip with PNG
  pictures ("Object not found", on the badge only). List the data files by
  type before cutting. A zip and a PNG reader on zlib are 480 lines and
  test on the PC against Python's zipfile and Pillow
  (`port/plugin/rct_mini.cpp`; on the badge).

## Scouting an emulator: PicoDrive, and the method

PicoDrive (irixxxx fork, `ea492ccd`) with its plain C cores (FAME/C, CZ80),
scouted on the PC only: Mega Drive and Master System go, Sega CD go with
cuts, 32X no-go. Host instructions a frame: a game 3.3 M (video 1.26,
YM2612 0.84 at 44.1 kHz, 68000 0.46, Z80 0.21), the same frame not drawn
2.0 M, Master System 1.0 M, Sega CD BIOS logo 5.5 M, a 32X menu 16 M with
the SH2 interpreters. 906 KB of RV32 code for all four systems, 1.25 MB
static. Its licence is its own: no sale, source with every modified
binary, not GPL-compatible, so GPL sibling files cannot be copied in as
they are (annejan/tanmatsu-picodrive `SCOUT.md`; PC only).

- **From host instructions to P4 time, emulator core in plain C: a line with
  an offset, ms = 2.75 + 3.30 x M.** M is the million x86-64 instructions a
  frame of the main thread; the P4 at 360 MHz, the YM2612 on core 1. It is a
  fit over 215 two-second windows of the demo Overdrive 2, correlation 0.98.
  One ratio from a 3 M frame (4.1 ms a million) said 26 ms for a stretch of
  6.3 M that took 22 to 24, and 17% late frames where 8% were measured. So
  calibrate on a light and a heavy scene, and stay between them: a Master
  System menu of 1.04 M took 4.0 ms, where the line says 6.2. It is integer
  code with the machine's RAM internal: float or 32-bit pixel work in PSRAM
  can be slower. Say which rate a verdict used (annejan/tanmatsu-picodrive
  0cff976, NOTES.md, "Overdrive 2 on the badge", `docs/badge-runs/`; on the
  badge).
- **A float-heavy engine is three times slower by the same count**: Grim
  Fandango's casino took 256 ms for 21.07 M PC instructions, 12.2 ms a
  million (debug build). Double maths in software and waits do not show in
  an instruction count, and its data is in PSRAM. Use the line above only for
  integer code with its data in internal RAM (annejan/tanmatsu-grim d7ae643; on the badge).
  After the `sqrt` and heap fixes the same engine works out at 5.5 to 6.8 ms a
  million at the docks: a division by the Descent 3 scout, with counts from
  the PC and turns a second from the badge (annejan/tanmatsu-descent3 1de3c16,
  `SCOUT.md`, "Speed"). Descent 3 itself took 10 to 12 ms a
  million as built from upstream and about 7 with its busy files in single
  precision, while the PC's count fell by only 4 %: such a gain does not show
  there (d041801, `tools/badgerate.py`; on the badge, without a
  renderer). With later shortcuts it was 6.5 (c124ebc).
- **Fewer instructions on the PC are not that much more speed.** Grim Fandango
  lost 16 and 22 % of them, and the docks then ran 15 and 10 % more turns a
  second on one core: waits, the copy to the panel and sound do not shrink
  (annejan/tanmatsu-grim b394506, NOTES.md, "Fifth badge test"; on the badge,
  one run). Take the PC's figure as an upper bound, unless memory waits fall
  too, as in Tux Racer (`diagnostics.md`, "Count cache misses on the PC").
- **One rate hides the maths library, even inside one game.** Wing Commander's
  drawing took 4.3 to 5.0 ms a million and its simulation 53 to 77: the PC does
  a double `sqrt` in one instruction, the P4 in a software loop. Count the
  calls of `sqrt` and `sin` and the divisions in `double` on their own in a
  scout (annejan/tanmatsu-wc1 f446006, NOTES.md, "Measured on the badge";
  on the badge, debug build).
- **Between the two: plain C with float and 8-bit drawing.** OpenXW took
  about 7.6 ms for a million PC instructions (64-bit, `-O2`). It is
  approximate: the PC and the badge did not fly the same flight
  (annejan/tanmatsu-xwing 17334e4, NOTES.md; on the badge).
- **The rate differs between the parts of one frame.** Jazz Jackrabbit 2 on one
  engine: tiles 5.3 ms a million, light 6.7, the building of the draw list
  11.7, which is C++ over many small objects. A cache that is neutral in
  instructions can lose: a table of 4 MB in PSRAM cost 1.6 ms a picture
  (annejan/tanmatsu-jazz2 cc462a2, NOTES.md; on the badge).
- **Two cores that both work from PSRAM slow each other down.** Do not add up
  parts that were measured one after the other and halve them. For Jazz
  Jackrabbit 2 that gave 36 to 40 pictures a second and the badge 27.3.
  Drawing on core 1 beside the game gave 4 % more than drawing after it: the
  build list went from 15.5 to 19.9 ms and the drawing from 25 to 37 ms over
  both cores. That PSRAM is the cause is likely, not proven (annejan/tanmatsu-jazz2
  2ef35f3, NOTES.md, "The badge, slot 2"; on the badge). A later
  build, with a draw list of half the instructions and the engine's code in
  PSRAM, made 43.2 there; drawing beside the game still gave only 5 % (e82de38,
  "The badge, slot 4"; the two changes were not measured apart).
  Descent 3 made the same 239 pictures both ways, with the panel on: beside the
  engine the drawing took 1.46 times as long, and the engine 1.14 times. The estimate
  had 1.2 and 1.04, so a level came to 54.2 ms and not 44.9. Let the test build do
  one scene in turns, 50 pictures with one core and 50 with both, and take the
  factors from that (annejan/tanmatsu-descent3 c31b69c, NOTES.md, `tools/twocores5.py`;
  on the badge).
- **Let one script measure both sides.** Exult's port has one call,
  `u7_cost()`, that gives milliseconds on the badge and millions of
  instructions on the PC. The same script on both then gives this engine's
  own rate by a division: 6 ms a million in drawing, and 23 in reading a part
  of the map, card included (annejan/tanmatsu-ultima7 27f8de9, NOTES.md; on the badge).
- **Scout through libretro** when the emulator has such a build: a frontend
  of 250 lines calls `retro_run` per frame, sets core options, and writes a
  save state before the heavy window so that callgrind starts there with no
  warm-up. The same frontend runs a second core unchanged for a comparison
  (`scout/harness.c`).
- **Count instructions per frame with `perf_event_open`**
  (`PERF_COUNT_HW_INSTRUCTIONS`, `exclude_kernel`) inside the harness, not
  with callgrind: it runs at full speed and agrees to three digits. Pick the
  light and heavy windows from that series, then use callgrind on those
  windows only. It also counts a `-m32` build where valgrind has no 32-bit
  tool, and works with `perf_event_paranoid` at 2 (annejan/tanmatsu-descent3 1de3c16,
  `scout_instructions()` in `patches/0036-*`; PC only).
  With `sample_period` at a million and a signal handler that notes the program counter, the same call gives a profile by
  function where `perf` and a 32-bit valgrind are missing.
- **Split a callgrind profile by source file of the exclusive cost**: the
  inclusive cost of a CPU core contains the video and sound work that its
  memory handlers start, so it overstates the CPU (`scout/cgsplit.py`).
- **Check `size` of the "more accurate" core first**: Genesis Plus GX has
  43 MB of static data against PicoDrive's 1.8 MB, and needs half as many
  instructions again.
- **A recompiler that lists RISC-V may mean RV64 only.** PicoDrive's SH2
  emitter compiles for RV32 (69 KB); nobody ran it.
- **Look for an old two-CPU handheld in the tree before moving sound to
  core 1**: PicoDrive still has the GP2X hooks that ran the YM2612 on that
  machine's second CPU (`POPT_EXT_FM`, `pico/memory.c`; read, not run).
- **Code size without a file list**: run each compile line of the host
  build's log again with `riscv32-esp-elf-gcc`, without `-fPIC`, `-flto`
  and `-g` (`scout/rv32-objects.sh`: 122 of 123 files in 30 s).
- **Test data**: free test suites (240p Test Suite) and scene demos from
  their authors' pages; test suites are still screens, so take a demo for
  the heavy case and say that no commercial game was measured. For the Sega
  8-bit machines smspower.org/Homebrew has what the makers upload; pouet.net
  has the demos. Read each page: some entries are a demo of a game that is
  sold.
  For the Atari machines (ST, 2600, 7800, Lynx) the Fujiology archive on ftp.untergrund.net
  keeps the demos by group, also when scene.org does not answer. Run them all on the PC with four pictures each. A black
  picture is not yet a fault: 17 of 223 demos for the 2600 and 7800 are music only, so listen for sound too
  (annejan/tanmatsu-atari7800 v0.1.0, README.md; PC only).
- **Check the picture with demos, by frame number, beside a second accurate
  emulator**: a sheet with both pictures every 600 frames finds a part that
  is black, early or missing. The reference can be wrong too. Genesis Plus GX
  showed noise in two Mega Drive demos that PicoDrive and BlastEm draw right,
  and the maker's own screenshot settled one; BlastEm builds as a libretro
  core. Before you read the glue, run the ROM in the core's own unmodified
  build: a film that ended 1.7 s early did so there too, so it is upstream's
  68000 timing (annejan/tanmatsu-picodrive 9c53804, NOTES.md, "Demos and
  homebrew", `tools/demos/`; PC only).
- Pass extra flags to an upstream Makefile in the environment (`CFLAGS=-g
  make`), not on the command line: `make CFLAGS=-g` replaces every
  `CFLAGS +=` of the Makefile.

It runs on the badge (annejan/tanmatsu-picodrive `docs/badge-runs/`; release
build, test scripts, nobody there): Mega Drive in play 59.4 to 60.1 frames a second at 10.7 ms a
frame of 16.7, the Overdrive demo 10.8 ms of 20 (17.2 in its heaviest 6 s),
Master System 4.0, Game Gear 2.1. The YM2612 on core 1 saves 1.4 to 1.6 ms.
17 AppFS pages.

Ten commercial Mega Drive games then ran at full speed from a script
(release build, C cores, YM2612 on core 1, sound at 32 kHz): 8.1 to 12.7 ms
a drawn frame on average, against 16.6. The heaviest was Vectorman, 14.5 ms
in play; it and Comix Zone drew 59.8 of 59.9 frames a second, the others
all. Golden Axe III runs as a 50 Hz machine: 9.8 ms of 20.0. Only Vectorman
and Comix Zone reached play, the others were in a title, demo or first
scene. The free test ROMs (9.0 to 10.8 ms) were a fair forecast, a little
low (annejan/tanmatsu-picodrive NOTES.md, "Badge runs",
`docs/badge-runs/2026-12-26-games-run*-record.txt`; on the badge).

What the port itself taught (annejan/tanmatsu-picodrive `components/picodrive/`):

- **A sound chip that is one global can move to the other core without a
  change to upstream.** Compile the chip's file once more under other names
  (`#define ym2612 fm1_ym2612`, then `#include` the `.c`), catch its calls
  with `--wrap`, put a frame's register writes and render lengths on a list,
  and let a worker play the list on the second chip one frame later. The
  worker must also run the engine's own mixer, which filters and limits: a
  plain add of the FM differed in 89 % of the samples, with the mixer 0
  differed in 2,400 frames of three ROMs. Copy the worker's chip back before
  a save state, and forward after a load (`port/pd_fm.c`, `pd_fm1.c`).
- An upstream switch that the main build does not use can be broken:
  `NO_32X` does not compile. Try it in the scout's trial build before the
  size estimate counts on it.
- No free homebrew for a system: write the test ROM. 83 lines of Python with
  hand-assembled Z80 give colour bars and a tone for the Game Gear and the
  Master System, and the picture can be checked by value
  (`tools/testrom/make_testrom.py`).

## OpenTTD: which release, and what its scout taught

Scouted on the PC only: go with cuts on OpenTTD 1.0.5 (2010), not on 16.0.
1.0.5 is 1.99 MB as RV32 without the network (6.90 MB for 16.0), 0.5 MB of
`.bss`, 8.2 MB of heap in a new game; a full 800x480 redraw is 2.1 to 4.3 M
host instructions and a tick 0.07 to 4.0 M. Seven script AIs take 14 MB
and have no memory limit there. Every window fits 800x480; 6 of 13 do not
fit 400x240. It is GPL-2.0-only: GPL-3 sibling files and Apache-2.0 files
cannot go in, the port kit (MIT) can, and ESP-IDF's Apache-2.0 makes a
release a question for the human (annejan/tanmatsu-openttd `SCOUT.md`,
a83e00f; PC only). The human released it with one plain sentence on that in
the README.

- **The middle releases can be the worst.** Limits are often raised in
  static tables first and moved to the heap years later: `.bss` is 0.5 MB
  in 1.0.5, 1.5 MB in 1.3.3, 19.3 MB in 1.10.3, 2.4 MB in 16.0. Run `size`
  on several tags, and build the oldest candidate first (2 minutes against
  23 for 16.0).
- **An old engine needs old data**: 1.0.5 crashes with OpenGFX 8.0 and runs
  with 0.4.7; the official site keeps every release.
- **Pre-2015 C++ on a current GCC may need `-fno-lifetime-dse`**: the
  compiler removes a store that a destructor makes (1.0.5 marks a closed
  window that way and crashed on a stale object).
- **The engine's null video driver is the scout's harness**: give it the
  real 8-bit blitter and a buffer, and wrap the tick, the usual frame and a
  forced full redraw in three `noinline` functions; one callgrind run gives
  all three.
- **A frame of changed parts can cost more than a full redraw**: 10.6 M
  against 6.6 M in a busy town of 16.0, because the dirty rectangles of
  dozens of vehicles overlap. Measure the frame on a busy view.
- **Print each window's smallest size before you promise a half-resolution
  mode.**
- **Peak RSS of a long run against massif of a short one**: 66 MB against
  24 MB with seven AIs. Take `/usr/bin/time -v` of the long run too, and
  plan a cap for a script engine.
- **An engine may checksum its data at every start**: 1.0.5 reads 66 MB for
  22 MB of files (an MD5 sum of every base-set file). `strace` with a sum
  of bytes per file shows it in a minute.
- **A good sign**: the engine's own `configure` lists small machines (PSP,
  WinCE, DOS) and has `--without-threads` and `--disable-network`.
- With CMake, `-DCMAKE_DISABLE_FIND_PACKAGE_<Name>=ON` switches off an
  optional library that has no option of its own. For a size scout of code
  with sockets, a stub header of 85 lines lets the network files compile
  with the bare toolchain; without it the size came out 1.3 MB too low
  (`scout/rv32-stubs/`).
- **What the port added** (annejan/tanmatsu-openttd a4ea5ca): 1.0.5 needs a music set to start
  (`gm/no_music.obm` from its own `bin/gm` will do), and with two sound sets
  that miss no file it takes the first, which can be NoSound: name it with
  `-S OpenSFX`. `-d 1` writes desync dumps to the card; give debug levels by
  name (PC only).
- **OpenTTD 1.0.5's computer players** need `ai/compat_0.7.nut` and
  `compat_1.0.nut` from the game's own `bin/ai` beside the AI files.
  Without them an AI dies with "the index 'GetMaxProduction' does not
  exist", which reads like a wrong version. A save made with AIs is a
  different load test in each build: without them the vehicles only run
  (11.5 ms a tick), with seven the load takes 42 to 49 s and a tick 36 to
  82 ms, so such a run says nothing about drawing or pacing. For speed runs
  use the build without AIs, or a busy save without AI companies. Say which
  build a number is from (annejan/tanmatsu-openttd 90a1792 and 6f3bfd5, runs 5, 6 and 8; on the badge).

## Scouting a DOS game through its rebuilt engine

From scouts of four space and flight games, all on the PC. X-Wing and Wing
Commander 1 have run on the badge since.

- **"Needs a modern GPU" can hold for the remaster only.** Look for the last
  call of the classic mode: in OpenXW and OpenTIE it is one function that
  gets 8-bit pixels and a palette. Read the source lists from the engine's
  own CMake files, leave out the GPU parts, and let one generated stub for
  each missing symbol report its first call: a run then proves what is not
  needed (annejan/tanmatsu-xwing 90d645a, `pc/gen.py`, `pc/stubs.sh`).
- **Look for a disassembly as well as a licence file.** libRealSpace has no
  licence, and `doc/decomp/strike.asm` with 309 comment lines that cite the
  original program (tanmatsu-strike a8527f0, not published). Name the origin
  in one sentence in the README. It does not hold up a release; a missing
  licence of the project itself is another matter (the table above).
- **An instruction count takes waiting in a loop for work.** Many of Exult's
  "long ticks" on the PC were that. Log the time beside the count
  (annejan/tanmatsu-ultima7 8b328d7, `u7_script.cc`; PC only).
- **A host instruction counter hides `memset` and `memcpy`**: a kilobyte is
  a few vector instructions. Wrap both with loops of 32-bit stores before
  you count. In X-Wing it brought 2.5 MB of clearing a picture to light
  (annejan/tanmatsu-xwing 90d645a, `pc/hl_mem.c`), in Abuse 4 to 17 % of the
  count (annejan/tanmatsu-abuse b98888a, `host/words.c`; PC only). callgrind can
  err the other way: it counts a `rep stosb` for each byte, and a clear of 768 KB
  looked like 25 % of SuperTux's work. Ask first whether the clear is needed: there
  a full background covered it (annejan/tanmatsu-supertux 27d572d, `port/sx_draw.c`, `covers()`; PC only).
- **Run every mission by script**, not one: 133 and 105 missions took
  minutes, and the busiest cost 2.5 times the median (annejan/tanmatsu-xwing 90d645a).
- **An engine that times itself gives its frame split for free**: wrap its
  performance-counter call with `-Wl,--wrap` and count instructions with
  `perf_event_open` there (annejan/tanmatsu-wc1 3f7fb99, `scout/hook.c`).
- **Measure the sound thread on its own**: an accurate FM emulator can cost
  more than the game (audio.md, "Which OPL emulator"). Abuse's OPL3 with
  effects took 390 to 490 ms a second on the badge, where the PC count gave at
  most 380 (annejan/tanmatsu-abuse 31983e7, NOTES.md).
- **An OpenGL 1.x game can be scouted without a GPU**: define all `gl*`
  functions in one file that forwards to Mesa, to nothing, or to a software
  renderer. "Nothing" gives the cost without drawing and a true heap figure
  (tanmatsu-strike a8527f0, not published, `scout/glshim.cpp`).
- **TinyGL is not the limit**: for one scene at 320x240 it took 129 M
  instructions a frame, a small rasteriser with only the modes that the game
  uses took 33 M (tanmatsu-strike a8527f0, not published, `scout/soft.cpp`). ScummVM's TinyGL has no
  `tglVertex2d`/`tglVertex3d` and no `glCopyTexImage2D`, and stops on an
  assert for a vertex outside `glBegin`.
- **Measure the price of drawing before you write the renderer.** Descent 3's
  null renderer keeps the polygons of each frame and draws the same list in several
  ways, each timed: 400 lines, and the PC's pictures show that it is honest. At
  400x240, with bands in internal RAM, 32-bit depth and textures in PSRAM, a
  tested pixel costs 81 to 86 ns flat, 180 to 194 textured with perspective every
  16 pixels, and 270 to 305 with coloured light; 20 % more while the engine runs
  on the other core, and 46 % in a later build with the panel on. A frame tests 2 to 2.8 screens of pixels
  (annejan/tanmatsu-descent3 c124ebc, `port/plugin/d3_draw.cpp`, `tools/badgedraw.py`;
  on the badge).
- **Three cheap cuts for a level drawn by OpenGL.** Merge equal vertices, draw
  in pieces of 32 triangles with a bounding sphere (113.6 to 99.6 million
  instructions on Neverball's heaviest level), and look for macros that hide
  `double` (`share/vec3.h`). Then count every level: its 191 took 10 to 100
  million a frame, median 21.1, the first 15.0 (tanmatsu-neverball 22c3991,
  `SCOUT.md`, `scout/softgl.c`, not published; PC only).
- **With small triangles the set-up is a third of the frame.** Tux Racer's
  own rasteriser takes about 2,100 instructions for each triangle drawn, so
  fewer pixels help less than you expect: 400x240 has 50 % more of them than
  320x200 and costs 27 % more (annejan/tanmatsu-tuxracer eb77ec4, `SCOUT.md`,
  `scout/softgl.c`; PC only).
- **A game that needs Tcl does not need the library.** List the API functions
  and the script commands that it uses. For Tux Racer about 200 dense lines of C
  replace 35 functions and read every script, 10 to 13 KB on RV32 (same
  source, `scout/minitcl.c`).
- **Hundreds of MB for a small DOS game** are often fixed arrays in vectors
  of structures, or `.bss` of another edition (12.6 of 15.3 MB in OpenTIE).
  massif on a `-m32` build and `nm --size-sort` name them (tanmatsu-strike a8527f0, not published; annejan/tanmatsu-xwing 90d645a).
- **A 32-bit PC build without 32-bit desktop libraries**: a static SDL2 with
  only the dummy drivers (annejan/tanmatsu-wc1 3f7fb99, `scout/build-host.sh`).
- **Count presents a second with the dummy video driver**: about 950 in a
  menu means that the engine relies on the monitor's refresh, so the port's
  present must block. Look for spinning key waits too (annejan/tanmatsu-wc1 3f7fb99).
- `make -n -B` lists all compiled sources; the log of a partial build does
  not (annejan/tanmatsu-wc1 3f7fb99).
- A GOG `.dat` beside a `.cue` or `.ins` can be a CD image with 2352-byte
  sectors: strip it to 2048-byte sectors and open it with 7z (tanmatsu-strike a8527f0, not published).
  `game.gog` of Pinball Fantasies Deluxe is one too, with the data at byte 24
  of a sector. Its folders give their real length, not whole sectors: a
  reader of one's own must round up, or it loses the last sector
  (annejan/tanmatsu-pinball 3b72009, `components/pinball/port/pb_files.c`; PC only).
- Two engines of one game family can read different data only: OpenTyrian
  plays Tyrian 2.1, OpenTyrian2000 plays Tyrian 2000. The first word of
  `tyrian.snd` (29 or 31) tells them apart (annejan/tanmatsu-tyrian a549f3d).
- **The engine's clock sets the budget.** Abuse runs at 15 steps a second, so
  a step may take 66.7 ms (`calc_speed()`; annejan/tanmatsu-abuse b98888a, `SCOUT.md`; PC only).
- **A libretro core is a ready platform layer** where the engine has one, as
  jazz2-native has: picture, keys and time in one file. `WITH_THREADS` off is
  right there, but read each `#if` on it: some turn caches off
  (annejan/tanmatsu-jazz2 cc462a2, NOTES.md, `SLOT.md`).
- **Judge the edition that the shop sells, not the first release.** Pinball
  Dreams of 1992 drives the sound card and the timer itself; the Deluxe
  programs that GOG sells use the driver interface of Pinball Fantasies, so
  the same app plays them (annejan/tanmatsu-pinball 6f16867, `SCOUT.md`; PC only).
- **Do not judge an unfinished engine by its README: let a bot play it.** 67
  dense lines that click the zones of the screens and fly with the engine's
  own pilot code won the first mission of Strike Commander. With each result
  set by the engine's test key, 36 missions in a row walked the campaign to
  its end: report those apart from missions really won. Push real SDL mouse
  events, because the engine's `pumpEvents()` sets its input again each
  frame. Compile only the scout's files with `-fno-access-control`: they read
  private members and the engine stays unchanged (tanmatsu-strike 1fd8e33,
  `scout/bot.cpp`, `SCOUT.md`, not published; PC only).
- **In a headless run without a frame limit, `SDL_GetTicks` and `SDL_Delay`
  must share one false clock**, or fade loops hang. End the harness with
  `_exit(0)`: a "double free" after four missions was the engine's
  destructors after `main`, not play. Let AddressSanitizer name the place
  before you report a crash (same source, `scout/scoutmain.cpp`).
- **Read the `cycles=` line of GOG's own DOSBox settings before you plan on
  an emulator.** Strike Commander has a fixed 25,000 a millisecond; DOSBox
  Pure on the badge gives 1,300 to 2,850 in real-mode games (same source,
  `SCOUT.md`, section 6).
- **Look for an engine's "extracted" file in the original program.**
  OpenTitus wants a `music.bin` that was cut out of the game. Titus the Fox
  has it in `FOX.COM`, a small loader with an LZW stream of the same kind as
  the `.SQZ` files; `Moktar.exe` is not packed. The port reads the music
  from the player's own program and asks for no extra file. GOG's
  `Moktar.exe` has no AdLib table for the sound effects: the port takes the
  one in `FOX.COM`, when that game is there too (annejan/tanmatsu-titus 200798e,
  `components/titus/port/tt_music.c`; PC only).
- **Tables and texts of the original program can come from the player's own copy
  of it.** Lattice (Hocus Pocus, MIT) has tables and menu texts in its source
  that are also in `HOCUS.EXE`. The player must have the program anyway, so the
  port reads them from there and does not ship them. Check the file's size and
  CRC-32 first. For each text keep only its place, length and CRC-32;
  at build time a script turns the string literals in a copy of the engine's
  source into `HP_TEXT(place)` and stops when a text or line is no longer there.
  Look up every list of numbers in the engine's source, not only the files that
  its notice names: eleven small tables (sound effects, items, jumps, damage,
  key codes, colours) were in other files. A host test compares each table with
  the engine's own: 76 texts, 16 large tables and 11 small ones (annejan/tanmatsu-hocus
  8cb61df, `components/hocus/change_engine.py`, `port/hp_exe.c`,
  `tools/find_text.py`, `host/test_exe.c`; it runs from the player's file on the
  badge, the comparison PC only).
- **The repository of an open engine or a fork can hold game files.**
  gtalis/OpenTitus has those of Moktar, pinball-fantasies-native the DOS
  demo, and pbf-table source text and pictures of Pinball Fantasies. List
  the tree on GitHub before you clone or pin it. From pbf-table the port
  copied two files and made no submodule (annejan/tanmatsu-titus 200798e, NOTES.md,
  "The engine"; annejan/tanmatsu-pinball 3b72009, `SCOUT.md`, NOTES.md).
- **An engine can refuse the shop's files.** Pinball Fantasies: Encore checks
  the hashes of the 1994 floppy files and turns the GOG release down. Compare
  its hash list with the files that a player can buy before you choose
  (annejan/tanmatsu-pinball 3b72009, `SCOUT.md`; read in Encore
  cf54291).
- GOG's Flashback is the remaster, and the DOS files inside it work as they
  are with REminiscence (annejan/tanmatsu-flashback f6a9a15, `SCOUT.md`; PC only).
