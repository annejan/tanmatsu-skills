# Other ports: what to take from each

The six ports this skill comes from, and a seventh, Supaplex, are one
author's. The same author also
wrote TIC-80's Tanmatsu system layer (nesbox/TIC-80 #3211), Portals
(annejan/tanmatsu-portals-grace), ScummVM, a SNES emulator and the USB HID
host app, all listed below. Other projects have put games, engines
and emulators on the badge and on other ESP32-P4 boards, and several
measured what the six never did: a refresh-driven flip, a third
framebuffer, PSRAM miss costs, the cost of `double`, a JIT. This file lists
them with the commit that was read, so a producer can open the right one
first. The findings are spread through the other references, each with its
source; this is the index.

All were read on 2026-12-07 at the commit given. A repository is
`github.com/<owner>/<name>`. "Badge" means the Tanmatsu or Konsool with
badge-bsp; "P4" means another ESP32-P4 board with its own panel driver, so
its display and storage code does not drop in. Some other boards run newer
chip revisions: the badge builds for revisions below 3 at 360 MHz, so a
number from a 400 MHz rev 3 board is an upper bound.

## Check before copying

Other ports are evidence, not authority. Three things to check before
copying anything:

- **What a frame rate counts.** winitboonkliang/doom-esp32p4 gives 70 fps as
  a "flip rate": it counts calls to `esp_lcd_panel_draw_bitmap` with no wait
  for the panel, and the game runs at 35 Hz, so a flip is not a new frame on
  the glass (`main/doom_port.cpp`, `README.md`, e3b8cd3). retro-go-tab5's
  headline "60 fps" GBA is emulated time: its performance section shows 15
  frames drawn and 46 skipped, and another line of the same README says
  about 30 drawn after a later rework (`README.md`, 4e8f0f2; `display.md`,
  `diagnostics.md`).
- **Whether the code does what the README says.** alexkid77/ESP32_QUAKE2's
  README puts `vid.colormap` in internal RAM; the code loads it with
  `malloc`, which goes to PSRAM first with `SPIRAM_MALLOC_ALWAYSINTERNAL=0`
  (`r_main.c:1244`, `sdkconfig.defaults:30`, fcbd56f).
- **The licence and the data.** Check both before copying. The template's
  CC0-1.0 text and `license_type` stay unless changed, and a port of a GPL
  engine needs every licence in the binary in `license_type` (`release.md`).
  Upstream OpenLara bundles an LGPL-2.1 minimp3 under a BSD-2-Clause
  project; tanmatsu-lara uses dr_mp3 instead (`choosing.md`). Game data is
  never shipped, not even as an install asset, unless the publisher made it
  freeware and upstream distributes it, as with Supaplex (`release.md`).

## On the badge

| Repository (commit) | What | Take from it |
|---|---|---|
| nullislandspace/tanmatsu-tadoom (d15df37) | Doom (PrBoom, vendored and edited), badge-bsp 0.9.9, ESP-IDF 5.5 | OPL2 music from the WAD's GENMIDI after a SoundFont "saturated the PSRAM bus" (`audio.md`); PrBoom's zone allocator is not thread-safe; a 1-byte `boolean` that looked like cache corruption (`symptoms.md`); the game task lowered to priority 1 so that USB HID events come through (c862160, `input.md`). No frame rate recorded. |
| daandobber/openjazzfortanmatsu (fe09314) | Jazz Jackrabbit on OpenJazz, on a real SDL3 | What the SDL3 component lacks on the badge: silent audio, a 3 KB audio thread, a slow chunked video path (`choosing.md`). |
| annejan/TIC-80, a fork of nesbox/TIC-80, branch main (8c19b30, upstream #3211) | TIC-80 fantasy console; the platform layer went upstream | 60 fps with no settle wait; PPA ARGB8888 to RGB565 in one pass; PPA present plus DFS off and a 256 KB L2 took 32 to 60 fps, about two thirds of it from the display path (`display.md`); the codec paces the game through a stream buffer (`audio.md`); an Fn-held pointer (`input.md`); carts as launcher apps through `interpreter` (`release.md`); upstreaming as the exception to rule 4 (`scaffold.md`). |
| annejan/tanmatsu-scummvm (f4f73b3, v0.6.0) | ScummVM, about 40 games on 15 engines, by the author of the six | Engines as plugin overlays on the card, past the 50-page limit (`choosing.md`); a game scan only when the folders change; `/int` reads off a PSRAM stack; a deep stall stack (`symptoms.md`, `storage-memory.md`, `diagnostics.md`). Since 75d57ae: FreeType compiled into the one plugin that needs it (app +31 KB instead of +499 KB, `CMakeLists.txt` `freetype_plugins`); Z-Vision (Zork Nemesis, Grand Inquisitor) taken from slow to smooth in three profiles (`symptoms.md`, sections 4 and 6; `display.md`); Return to Zork from GOG's CD image (2352-byte Mode 1 sectors: bytes 16 to 2064 of each, then `7z x`; its music is Ogg, so silent without Vorbis). |
| annejan/tanmatsu-snes (803052a) | SNES, Retro_Metro's core as an unchanged submodule, by the same author | The codec's real rate, measured per boot; skip-draw thresholds (`audio.md`); a PPA stride and a mailbox (`display.md`); pad numberings (`input.md`); an exit that logs each step (`diagnostics.md`). SA-1 games run at full speed: Kirby Super Star at 60 frames a second, 24 to 60 drawn, no sound dropouts (`README.md`, 210398f; on the badge). Battery saves go through a save task (`symptoms.md`, group 7). |
| annejan/tanmatsu-devilutionx (b70f8bf) | Diablo and Hellfire on DevilutionX 1.5.5, an SDL 1.2 shim | Refresh-signal flip, PPA L8 at 6.4 ms (`display.md`); films in small modes. Release 2,186,096 bytes, 34 pages. Two DevilutionX 1.5.5 traps: saves (`storage-memory.md`, "Symptom, cause, fix") and a build option (`symptoms.md`, section 12). |
| annejan/tanmatsu-fallout (f35e000) | Fallout 1 and 2 on fallout1-ce and fallout2-ce, one engine binary, two launcher apps | The light-blue blinks of a heap walk (`symptoms.md`, section 5). Blocky films from fallout1-ce's film decoder (`symptoms.md`, section 5). |
| annejan/tanmatsu-amiga (869ea44, 0.3.1) | Amiga 500 emulator | Refresh-signal flip at 44 to 50 pictures a second (`display.md`); 5.7 MB save states in 1.5 s (`storage-memory.md`). A colour change switchable at run time keeps the core's default off, so PC-hash checks against older builds stay valid. 13 menu rows in 480 lines at 26 px each, no scrolling. The CD32 (3d8fd81): a CD streamed from the card while the emulator runs, data and music each through a ring of 32 sectors (slot `lsn % 32`, release/acquire atomics) that a task on core 0 (priority 6, 5 ms sleep when idle) reads ahead; the emulator's task only copies, and a sector not there yet is a wait (data) or silence (music). Pinball Fantasies CD32 played its CD music at a steady 50 frames a second on the badge (`components/port/akiko.c`, `ring_take()`, `ring_fill()`; `port.c`, `cd_task()`). A GPL device for an MIT core: the core patch adds only a hooks struct, NULL by default, and the device lives in the app; with NULL the PC gives the same pictures and sound as the unpatched core (`patches/47-cd32-akiko.diff`). |
| annejan/tanmatsu-xcom (a8f67af) | X-COM: UFO Defense on OpenXcom with yaml-cpp | `shared_ptr` without mutexes (`symptoms.md`, section 3); the globe shader in `float`. Natively UFO takes 38.5 to 47 MiB; four changes bring it under 28 MB (`storage-memory.md`, "Symptom, cause, fix"). Square pixels by default, with a picture-shape switch at run time (`display.md`, f5e3dd7). |
| annejan/tanmatsu-frotz (bf877f8) | Infocom's text adventures on Frotz 2.55, an unchanged submodule | A text grid drawn through pax glyph by glyph is fast enough for typing, with no PSRAM tuning (on the badge); host tests with stubbed badge headers, and pax's rotation measured for a hand copy (`diagnostics.md`, `display.md`); back to the list on the power button (`input.md`). Frotz traps: the curses, dumb and X11 front ends report a DECSystem-20 for versions 1 to 5, and Beyond Zork then asks whether the terminal is a VT220, so report `INTERP_MSDOS` and show codes 24 to 27 (the IBM PC's arrows) as U+2191, U+2193, U+2192, U+2190 (`components/frotz/port/tm_os.c`, `os_init_screen()`; `tm_screen.c`, `os_display_char()`; 431b768, 06225e6). The core calls `end_of_sound()` only on DJGPP (`src/common/process.c:290-293`): call it from `os_tick()` when a sample has ended (792a142). Without `f_setup.blorb_file`, `z_draw_picture()` raises `ERR_PICTURE_MISSING` (`src/common/screen.c:981-984`): name the .MG1 file there, as X11 Frotz does; MCGA's 320x200 fills the panel at 5/2 across and 12/5 down (`tm_pictures.c`, 540739f). `restart_screen()` leaves `cwp` at `wp + 8` (`screen.c:816`), and `erase_screen()` reaches `update_cursor()` (`:130-134`) before a window is selected: ASan on the host reports a global overflow, so build host tests with `--param asan-globals=0`; on the badge the read takes the next static and `os_set_cursor()` clamps it (tanmatsu-frotz NOTES.md, not published). |
| annejan/tanmatsu-keen (9364174) | Commander Keen 1 to 5 on Commander Genius 58a3c4f, SDL 2's own blitters under an SDL2 shim | Real SDL 2 surface code with the dynamic API off (`scaffold.md`); Keen 5's load brought under the free PSRAM: sounds in a 22050 Hz mono mix format, one sprite set (`audio.md`; `storage-memory.md`, "Symptom, cause, fix"); a lookup that walked from `/` (`storage-memory.md`); XPM fonts left out (`scaffold.md`). Keen 5 crashed at load (load fault at address 4 in `GsSurface::createCopy`): `GsTilemap::optimizeSurface()` queues a task that copies every tile sheet to a texture for `useScrollTexels`, a drawing path that is off and has no setting, and the task met a NULL surface. Patched to queue it only when that path is on (`GsKit/graphics/GsTilemap.cpp:84-98`; `components/commandergenius/CMakeLists.txt:222-235`; NOTES.md builds 1 and 2; on the badge). |
| annejan/tanmatsu-port-kit (6017341) | The shared pieces of these ports as ESP-IDF components, split by licence | Pin it instead of copying (`scaffold.md`). Built, not yet run on the badge. |
| annejan/konsool-HID (05bec01) | The USB HID host app that `badge_hid` comes from | The right gamepad button names for standard, PlayStation and DualShock 3 pads, and triggers on pads without brake and accelerator (`input.md`). |
| annejan/tanmatsu-portals-grace (f2f14ff) | Portals, a portal puzzle game written for the badge, on GraceLoader and SynthEngine3D | Host tests at the badge's frame rates and replays of reports (`diagnostics.md`); films on the host and physics fingerprints (in the repository only); the SD 0x106 buffer named (`storage-memory.md`); GraceLoader rules (`tanmatsu` skill, conventions.md). |
| nullislandspace/synthengine3D (9d00f55) | A software 3D engine for GraceLoader apps | Triple buffering on `on_refresh_done`; PPA traps; a bilinear-only scaler (`display.md`). |
| nullislandspace/tanmatsu-synthminer-grace (df7f217) | A block-world game on that engine; `claudeplans/synthminer.md` is a log of measured findings (F-nn) | Depth plane in internal RAM, `-Os` and `floorf` costs, a small hot struct in PSRAM (`storage-memory.md`, `scaffold.md`). |
| nullislandspace/tanmatsu-graceloader (6bee924) | The loader for `app.so` apps | The `--wrap` of the DPI callback registration (`display.md`); DFS against SD DMA; SD write retries; SPM and LP RAM bounce buffers (`storage-memory.md`). |
| nullislandspace/tanmatsu-blinkensisters (c984d24) | A 2D platformer, native | A PPA cost model; one mixer task owns I2S; JPEG MCU padding (`display.md`, `audio.md`, `symptoms.md`). |
| nullislandspace/tanmatsu-simd-tests (8b1b171) | PIE (SIMD) tests and H.264 kernels | Which PIE operations pay (4.5x for saturating adds on 16-byte rows, none for a 3:1 byte interleave, which PIE cannot shuffle (`convert_image_to_ppa`: a scalar word-pack gave 1.06x)) and the rules for writing it: one `asm` block, constants loaded once, `vldbc.8` broadcasts, the `usar` pattern for unaligned loads (the repository's `simd_findings.md`). |
| nullislandspace/tanmatsu-videoplayer (12d0441) | AVI player: software H.264, hardware MJPEG | For FMV: H.264 in software is about 100 ms a frame at 800x336; MJPEG uses the hardware decoder up to 800x480 at 5-10 times the file size (`h264_changes.md:220-228`, `README.md:34-36,103-118`). |
| badgeteam/tanmatsu-c64 (5ef8625; a fork of ranzbak/c64-konsool) | C64 emulator (T-HMI-C64) | The tearing-effect signal came 30 times a second, not 60, so the emulator now runs from an `esp_timer` (`tanmatsu` skill, conventions.md; `display.md`); byte-identical screenshots on the host (`diagnostics.md`); `FATFS_VOLUME_COUNT=3` for USB disks (`storage-memory.md`); invisible Kconfig symbols (`scaffold.md`). Later: the codec's rate counted by the DMA (`audio.md`, 8283cd1); a wrong `LAX zp,Y` that hung a fast loader, found by reading the loop it spun in (`symptoms.md`, section 4; `diagnostics.md`; 144623d); fixes to Espressif's `hid_host` example (`input.md`); a Makefile that refuses the serial targets (`tanmatsu` skill, conventions.md; 6a1c065). Edge of Disgrace fixes on the host build: unconnected VIC bits, a DMA-delayed write carried into the next line (`symptoms.md`, sections 4 and 5), the slow path as oracle (`diagnostics.md`) (PR #18, not merged). VICE as a scripted reference through annejan/vice-mcp: use v4.0.0 or later, on port 6520, not 6510; builds before `9753bc58ab` crash when polled (a use-after-free in the trap dispatch); pause and run-until stop only at the end of a frame, so patch a RAM stub that stores `$d012` to find the raster line where code runs (`CLAUDE.md`, "VICE as an oracle, through the MCP build", c330925; PR #18, not merged). |
| ranzbak/konsoolnes (ac60801); badgeteam/tanmatsu-nofrendo (27a8950) | NES (nofrendo) | A frame timer in ticks ran at 100 Hz (`scaffold.md`); offset-binary samples on a signed codec (`tanmatsu` skill). |
| Irak4t0n/HowBoyMatsu (f842dbb); Irak4t0n/MatsuMonsterMesh (27f7076) | Game Boy Color (gnuboy) | Poll key levels per frame (`input.md`); a one-frame audio queue underruns (`audio.md`); pax-gfx rotated text at 640 ms for 31 lines, a glyph cache under 5 ms (MatsuMonsterMesh `DEVLOG.md:416-441`). |
| Irak4t0n/HowBoyAdvance (d2ed744) | Game Boy Advance with a gpSP dynarec | A JIT in an AppFS app: a second, executable mapping of PSRAM (`choosing.md`). Replaces the BSP's I2S channel (`tanmatsu` skill). |
| Nicolai-Electronics/tanmatsu-xtulator (af9c523) | 80186 PC | PPA colour conversion while rotating; BSP scancodes are PC set 1 (`display.md`, `input.md`). |
| HeathenUK/trackmatsu (4263f25) | MOD/XM/IT and VGM player | Headphone jack handling under CC0, silence preloaded before I2S starts, larger blocks against crackle (`audio.md`). |
| daandobber/DiscoMatsu (65006e9) | USB CD audio player | Raw Bulk-Only and SCSI for audio CDs (READ TOC, READ CD of 8 sectors); USB host tasks at priority 20, just below ESP-Hosted's 23 (`input.md`). For a game with CD music read from a real drive. |
| nullislandspace/tanmatsu-badgenet (a61329c) | Sharing a badge over the network | BadgeLink over TCP (`shared-badge.md`); the forwarded consoles are fine to read, never to flash. Warning: badgenet's RFC2217 proxy opens the C6's tty and holds it open, and it is there for remote esptool use. This skill forbids that on a running badge: a C6 reset takes the radio and the running badge down. Do not install the C6 unit, and never point esptool, `make flash` or `idf.py flash` at either console (`tanmatsu` skill). |

## On other ESP32-P4 boards

| Repository (commit) | What, board | Take from it |
|---|---|---|
| raoulh/esp_duke (47add56) | Duke Nukem 3D (Chocolate Duke3D), Waveshare 720x1280 and 800x1280; 338 commits, `docs/done/T*.md` in French | The closest sibling of tanmatsu-duke3d. A refresh-driven flip, PSRAM miss cost, hot globals in internal RAM, `-Og` to `-O2`, QIO, a per-frame CRC, the `double` mixer measured, OPL off the game core (`display.md`, `storage-memory.md`, `scaffold.md`, `audio.md`, `diagnostics.md`). Read its fixes to the engine before you debug one: it fixed Chocolate's `setviewtotile()` row step (the sheared save-game picture) in a14a750, and tanmatsu-duke3d found the same bug again in cf9122f. |
| winitboonkliang/doom-esp32p4, -hd (e3b8cd3, 43d64fd) | Doom (doomgeneric), Guition 800x1280 | A lower pixel clock handed PSRAM bandwidth back; conversion on the other core was slower (`display.md`). Its 70 fps is a flip rate, as its README says. |
| alexkid77/ESP32P4DOOM (b808177) | Doom, blocking PPA calls | A relative save path (`./temp.dsg`) panicked on the ESP-IDF VFS; save under the mount point (b808177). |
| espressif/esp32-quake (fe81f28) | Quake, P4 EV board | A DMA-position sound ring, CD music from cue/bin, a commented-out 320x200 option to compare `timedemo demo3` with published DOS results (`audio.md`, `diagnostics.md`). |
| alexkid77/ESP32_QUAKE2 (fcbd56f) | Quake 2, P4 EV board | Internal 8-bit screen and z-buffer; level-change freeing; mouse defaults for low frame rates (`+set sensitivity 6`, `main/main.c:58-65`). |
| alexkid77/openlara_esp32p4 (7372f72) | A second OpenLara | The default malloc threshold starved the SD driver (`storage-memory.md`); 400 MHz aborted on early silicon. |
| espressif/esp32-scummvm (52b4c6f5da); fiedoruk/tab5adv (7629a2c) | ScummVM, EV board and M5Stack Tab5 | tab5adv's ScummVM, built with only the engines its game list needs, is 8.2 MB (`choosing.md`); ScummVM's own configure as an ExternalProject; a block cache under FatFs; a mixer block for the worst call (`audio.md`). |
| Octo-o-o-o/m5stack_tab5_jinyong (7c9db3e) | Heroes of Jin Yong (1996 DOS RPG), Tab5; `docs/HANDHELD_PORT_PLAYBOOK.md` lists 41 traps | Key repeat rules (`input.md`), pre-rendered OPL music, music loaded outside the mixer lock (`audio.md`), C++ exceptions (`symptoms.md`), the largest block (`storage-memory.md`), the header overlay trap (`scaffold.md`). |
| yejun/tab5-pc (c630772); winitboonkliang/windows95-esp32p4 (022d187) | tiny386 PC, DOS and Windows 95 | Whether emulation can replace a port (`choosing.md`: no, for 3D games); stdio's unbuffered trap and SD command costs (`storage-memory.md`); jump tables (`scaffold.md`). |
| amcchord/M5Tab-Macintosh (2a1b7a8) | BasiliskII 68k Mac, Tab5 | Cluster size and SD speed; uncached writes to a PSRAM picture; TCM is slower for code (`storage-memory.md`, `display.md`). |
| Layer812/X68KTab5 (b4371e7) | X68000, Tab5 | A guarded configure-time patch of a pinned submodule; a PIE copy at 0.49 cycles a byte. |
| midworld/gpsp-esp32 (0015ff0) | GBA with an RV32 JIT, rev 3.1 at 400 MHz | PSRAM bandwidth (`storage-memory.md`), timer-mastered audio drift control (`audio.md`), JIT cache sync (`choosing.md`). |
| andjiang0083/retro-go-tab5 (4e8f0f2) | retro-go with the gpSP dynarec, Tab5 | Triple buffering that wedged the panel; PPA traps; host-against-board frame hashes (`display.md`, `diagnostics.md`). |
| zhing2006/esp-gbx (34593aa) | GB/GBC/GBA from scratch; `docs/esp32p4-performance.md` measures P4 rev 1.3 caches | LP RAM is slow as well as DMA-unsafe; the L2 at 256 KB bought little; nothrow `new` aborts without exceptions (`scaffold.md`). |
| go-go-golems/gb-riscv32 (1e32fdf) | Game Boy ROMs recompiled to RV32 on the host, PicoCalc P4 rev 1.3 | PIE costs on rev 1.3 (about 2.5 cycles an ALU op, no overlap with scalar code); a board lease for agents on a PicoCalc; on the badge this skill's shared-badge protocol applies instead (`shared-badge.md`). |
| adafruit/Adafruit_Retro_Metro (417f289) | Multi-system emulator, Metro P4 | Its SNES core drops into a badge port unchanged as a component (annejan/tanmatsu-snes, `choosing.md`). L2 size and line measured; a drift-correcting audio ring; "GAME and DISPLAYED" counters (`scaffold.md`, `audio.md`, `diagnostics.md`). |
| fcipaq/snes9x_esp32 (0c3a9a1) | Snes9x on retro-go | A panel driver with no PSRAM framebuffers at all: one-line DMA buffers filled in the interrupt. Does not fit badge-bsp. |

## Not a P4, still worth reading

adafruit/Adafruit_Arcade_Machines (4e8d03d) runs arcade machines, consoles and
SCUMM adventures on an RP2350 (Fruit Jam) and a Feather ESP32. Its
`extras/DEVNOTES.md` writes down its method: how to A/B a noisy game, a frame
limiter that repays overruns, an engine that must mix more sound after a slow
frame, and that two of six changes in one round measured nothing, so measure
after each one (`audio.md`, `diagnostics.md`). Its numbers do not transfer;
its method does.
