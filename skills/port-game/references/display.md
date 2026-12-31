# Display: the game's frames on the 800x480 panel

This file covers the video path of a port: which size to render at, how the
Pixel Processing Accelerator (PPA) scales and rotates the picture into the
panel's framebuffers, how 8-bit paletted frames become RGB565, what the second
core can and cannot do, and which numbers to log. Read it before the first
build draws a frame, and again when the frame rate is the problem. Panel
geometry, `bsp_configuration_t` and the `bsp_display_blit` argument order are
in the base `tanmatsu` skill. All six ports, and Supaplex after them, use
ESP-IDF v6.0.2 and badge-bsp 2.0.3. Paths are relative to the named
repository, and `port/` is short for `components/<game>/port/`. Times are
per frame, from debug logs on the badge.

## Pick a present path

| Renderer | Present path | Copy from |
|---|---|---|
| Truecolour software renderer that writes RGB565 | Two RGB565 pictures. PPA scale and rotate on core 1 into the panel framebuffer. Optional sharp text layer. | tanmatsu-duke3d: `port/display.c` (e571d6a), plus `compose_overlay()` from tanmatsu-lara `main/display.c` (f15b3e5) for a sharp text layer |
| 8-bit paletted, frame up to 400x240 | 8-bit frame in internal RAM. CPU table loop on the game core (2.1 to 3.2 ms at 320x200). Then as above. | tanmatsu-duke3d: `components/duke3d/port/sdl12_video.c`, `present()` and `convert()` (frames up to 320x240); `port/display.c`. tanmatsu-shadowwarrior: `port/sw_layer.c`, `setvideomode()` and `convert()` (up to 400x240) |
| 8-bit paletted, 640x400 and larger | PPA blend engine converts L8 to RGB565 through a colour table (blocking, on the game core). Then as above. | tanmatsu-descent: `components/esp_driver_ppa/`; `components/dxx/port/sdl12_video.c`, `SDL_UpperBlit()` |
| 8-bit paletted, large, and the game core is the limit | Game core copies the 8-bit frame with the GDMA. Core 1 does the PPA blend, then scale and rotate. | tanmatsu-shockolate: `components/shockolate/port/sdl_video.c` and `port/display.c` (4997e4c), with `components/esp_driver_ppa/` (63c074e). See "On core 1" below |
| Truecolour renderer that writes 32-bit pixels | One PPA scale-rotate call reads ARGB8888 and writes RGB565: no CPU conversion. Ask the engine for BGRA byte order, which is what the PPA calls ARGB8888 on this little-endian core. | annejan/TIC-80: `src/system/tanmatsu/display.c:93-102,275-317` (8c19b30) |

For a new port, take `port/display.c` and `display.h` from tanmatsu-duke3d:
the newest copy, with fractional scale, non-square pixels and a timer sleep.
tanmatsu-supaplex has the same file plus `display_present_wait_ms()`, a wait
with a time limit (efae91c). Add the text layer from tanmatsu-lara only if
the game needs it.

## Scale and rotate with the PPA, into the panel's own framebuffers

**Render landscape at the game's size and let one PPA call do the rest.** The
panel is 480x800 portrait and the BSP reports rotation 270. A CPU loop that
rotates and scales touches every panel pixel in PSRAM. The PPA does it by DMA.

1. Ask for RGB565 and two framebuffers: `requested_color_format =
   BSP_DISPLAY_COLOR_FORMAT_16_565RGB`, `num_fbs = 2` in the
   `bsp_configuration_t` (`main/main.c`; `main/main.cpp` in tanmatsu-lara).
2. Get the driver's buffers: `bsp_display_get_panel()`, then
   `esp_lcd_dpi_panel_get_frame_buffer(panel, 2, &fb, &fb_back)`.
3. Allocate each game picture with `heap_caps_aligned_calloc(64, ...)` in
   PSRAM, size rounded up to 64 (`display_alloc_buffer()`). The driver
   rejects a PPA output buffer that is not cache-line aligned: "out.buffer
   addr or out.buffer_size not aligned to cache line size" (ESP-IDF
   `esp_driver_ppa/src/ppa_core.c`, `ppa_check_buffer_alignment()`). The
   line is the L2 line: 64 bytes by default, 128 in a port that sets
   `CONFIG_CACHE_L2_CACHE_LINE_128B` (tanmatsu-snes, tanmatsu-dethrace,
   tanmatsu-dosbox). There, align the buffer and `buffer_size` to 128: the
   PPA refused tanmatsu-dosbox's 64-aligned pictures (build 4, on the
   badge; fixed in `components/dosbox/port/dbp_video.cpp`,
   `PICTURE_ALIGN`, 0591ef3). `tpk_display_alloc_buffer()` of the port kit
   aligns to 128 since 164bf24 (annejan/tanmatsu-port-kit
   `components/tpk_display/src/tpk_display.c`, `BUFFER_ALIGNMENT`; not yet
   built or run on the badge); an older pin aligns to 64. 128 is right for
   both lines.
4. Register one client: `oper_type = PPA_OPERATION_SRM`,
   `max_pending_trans_num = 1`.
5. Call `ppa_do_scale_rotate_mirror()` with these fields (`present_now()`):

| Field | Value |
|---|---|
| `in.buffer`, `in.pic_w/h`, `in.block_w/h` | the whole game picture, offsets 0; or a stride, below |
| `in.srm_cm`, `out.srm_cm` | `PPA_SRM_COLOR_MODE_RGB565` |
| `out.buffer` | the framebuffer that is not on screen |
| `out.buffer_size` | `panel_width * panel_height * 2` |
| `out.pic_w`, `out.pic_h` | 480, 800 (panel memory, not the landscape view) |
| `out.block_offset_x/y` | centring offsets, in panel coordinates |
| `rotation_angle` | `PPA_SRM_ROTATION_ANGLE_270` (from `bsp_display_get_default_rotation()`) |
| `scale_x`, `scale_y` | along the picture's width and height, before the rotation |
| `mode` | `PPA_TRANS_MODE_BLOCKING` |

6. Flip: `bsp_display_blit(0, offset_y, panel_width, offset_y + blit_height,
   draw_fb + offset_y * panel_width)`, then `bsp_display_wait(UINT32_MAX)`,
   then swap the two pointers. When the buffer is one of the driver's own, the
   DPI driver writes the cache back and switches to it. It copies nothing.
7. Paint the letterbox black once per size change, in both buffers, and
   `esp_cache_msync()` them (`layout()`). Nothing else writes there.
8. Keep the CPU fallback (`present_cpu()` and a scratch buffer). It makes a
   PPA error a slow picture instead of a black one.

**Let the PPA read the engine's own buffer, with a stride.** `in.pic_w` is
the row length in memory and `in.block_w` the width to take, so a picture
inside a wider buffer needs no copy. The SNES emulator renders 256 pixels
into rows of 512: `in.pic_w = 512`, `in.block_w = 256`. Its per-frame
`memcpy` into a game picture was 8.6% of a Mario Kart race (profile on the
badge). Without it, races drew 35 to 38 frames a second, up from 28 to 33.
The emulator renders into one of three screen blocks and takes one that
the display is not reading. A host test gave byte-identical frames with the
blocks rotated and every 4th frame skipped (tanmatsu-snes
`components/snes/port/display.c:184`, `display_set_picture_stride()`;
`snes_port.c:546,563`, `pick_screen()`, `present_frame()`; 803052a).

**The PPA scales in steps of 1/16, each direction by itself.** Round the
factor down to a sixteenth. Add a small amount before `floorf()`: `200 *
1.2f` is a little over 240, and the first Duke3D run logged "1.9375x by
2.3125x as 462x620" where 2.0 by 2.375 fits (tanmatsu-duke3d:
`port/display.c`, `layout()`, 9bae467). Log that layout line once per mode.

**Without the PPA: measure where pax puts a pixel.** To copy an upright
canvas into pax's rotated buffer by hand, clear the buffer to black, set
(0,0), (1,0) and (0,1) with `pax_set_pixel()`, and find each in the raw
memory: a pixel goes to origin + x * step_x + y * step_y. A red pixel at
the origin reads 0xF800 when the buffer keeps the CPU's byte order
(tanmatsu-frotz `components/frotz/port/tm_v6.c:44-76`, `find_layout()`,
540739f).

## Present from a task on core 1

**Hand the picture to a present task and draw the next frame at once.** The
task (priority 8, core 1, 4096 bytes of stack) waits for a notify, runs
`present_now()` and gives a semaphore. `display_present_async()` takes that
semaphore first, so it returns when the previous picture is on the panel. The
game alternates between two pictures. In OpenLara the present cost on the
game thread went from about 6 ms (commit message, 1a5d4ce) to 0.03 ms (log:
"present 0.03" in a level). tanmatsu-lara: `main/display.c`,
`display_present_async_overlay()`.

- **A game that runs faster than the present path: a one-slot mailbox.**
  The newest picture replaces one that waits, and the game draws into a
  third picture. The SNES emulator presented only when the present task
  was idle: 60 frames run, 32 to 40 drawn. With the mailbox, menus drew 57
  to 62 (on the badge). The panel stays double-buffered: the third buffer is
  a source picture, not a deeper present queue, so the Tab5 wedge below
  does not apply (tanmatsu-snes `components/snes/port/display.c`,
  `display_present_async()`, `display_picture_busy()`, 803052a).
- An engine that does not redraw the whole frame needs the previous picture.
  OpenLara copies it when a frame starts without a clear (tanmatsu-lara:
  `components/openlara/src/gapi/sw.h`, `swFreshen()`). System Shock redraws
  only changed parts, so its buffers cannot swap: it uses the snapshot below.
- Call `display_present_wait()` before a mode change frees a picture.
- Before a restart to the launcher, stop the sound and wait for the last
  picture. A restart while the PPA writes or I2S plays can leave the badge
  on a light-blue screen: `esp_restart()` does not reset every peripheral
  (tanmatsu-scummvm 44e40d8). Supaplex does this on every way out, with a
  500 ms limit so that a hung game still goes (tanmatsu-supaplex:
  `port/sp_tanmatsu.c`, `sp_tanmatsu_quit()`, efae91c).
- Do not busy-wait in this task. The first `display.c` busy-waited up to
  11 ms a frame on core 1, where the USB host tasks also run (tanmatsu-lara
  still does). Red Alert replaced that with a one-shot `esp_timer` and a
  semaphore (`sleep_us()`, tanmatsu-redalert 12be5f5). Its dead mouse had
  another cause, so the starvation is a risk, not a measurement.
- **A game that swaps pages needs no copy for the second core.** An emulated game
  that shows one page and draws in the hidden one lets core 1 convert the shown
  page while core 0 goes on. Epic Pinball with the whole table in view went from 30
  to 39 pictures a second to 58 to 60, outside table changes and test pictures. Count
  on a PC first how often the shown page
  changes in the next frame (annejan/tanmatsu-pinball 8e6578c, `show()` in
  `components/pinball/port/pb_app.c`; on the badge).

## The flip wait sets the frame-rate ceiling

**One present cycle is 16.8 ms plus the PPA call, whatever the game does.**
A flip takes effect when the current refresh ends, so the old front buffer
is not written for `FLIP_SETTLE_US` (16800, one 60 Hz refresh) after the
flip. The PPA call starts after that wait, with no vsync signal in use.

| Picture | Ceiling in the log | Line |
|---|---|---|
| 320x200 (Duke3D) | 44.7 fps | "22.4 ms a frame, 16.5 game, 2.8 colour conversion, 3.1 waiting for the panel" |
| 640x480 (System Shock, menu) | 34.7 fps | "game 0.79 convert 5.60 wait 22.42" |
| 640x400 (Red Alert, PPA L8 blend in the present task) | 34 fps, steady | tanmatsu-redalert issue #4: present task about 29 ms (5.8 conversion, 23 scale, rotate and flip); the game thread waits 12 to 21 ms |
| 640x480 (Diablo, PPA L8 blend in the game task) | 33 to 34 fps | tanmatsu-devilutionx build 3: "29.4 ms a frame, 11.9 game, 6.4 colour conversion, 11.2 waiting for the panel" |

Waiting above zero means the present path is the limit, not the game. The
first six ports use the fixed settle timer, and none tried a third
framebuffer. Four later ports replaced the timer with a wait on the panel's
refresh signal and measured the result on the badge: Diablo, ScummVM, the
SNES and the Amiga (next section). Other P4 projects use the
refresh callback too, against other baselines: esp_duke went from one
blocking framebuffer to two, and Retro_Metro already waited on
`on_refresh_done` and split the flip into begin and wait.

## Past the ceiling: wait for the refresh, not for a timer

**Flip, then wait for the driver's `on_refresh_done`, not a fixed 16.8 ms.**
ESP-IDF v6.1.1 calls it `on_frame_buf_complete`; the old name still works, with a warning (on the badge,
annejan/tanmatsu-aitd ac2de49).
P4 projects that wait on the refresh callback:

| Project | Buffers | Result (the author's numbers, against the author's own baseline) |
|---|---|---|
| raoulh/esp_duke (Duke3D, Waveshare P4 board; its source names the callback `on_frame_buf_complete`) | 2 | menus from 27 to 38 ms (about 30 fps) to 17.6 ms, about 56 fps (`docs/done/T3.5-double-buffering.md:37`, 9adb6b8) |
| adafruit/Adafruit_Retro_Metro (emulators, Metro P4) | 2, flip split into begin and wait | NES from 29 to 58 frames shown a second (`extras/DEVNOTES.md:1043`) |
| nullislandspace/synthengine3D (SynthEngine, on the Tanmatsu) | 3 | design, not measured: a game slower than 60 Hz never waits (`docs/architecture.md:47-56`, 9d00f55) |
| annejan/tanmatsu-amiga (Amiga emulator, BSP blit) | 2 | 44 to 50 pictures a second; flip wait at most 13.3 down to 0.9 ms (`components/port/panel.c`, `panel_refresh.c`, 869ea44; on the badge) |
| annejan/tanmatsu-scummvm (BSP blit) | 2 | "Flip wait: 0.5 ms a frame on average, 0 of 600 without a refresh signal", was a fixed 16.8 ms (d91fe21; on the badge) |
| annejan/tanmatsu-snes (BSP blit) | 2 | no measurable change in Star Fox, where the emulator is the limit: the refresh flip pays only when the flip wait is on the critical path (`display.c`, `present_now()`, 8a0f99a; on the badge) |
| annejan/tanmatsu-devilutionx (Diablo, on the Tanmatsu, with the BSP blit) | 2 | measured on the badge, same build otherwise: 33 to 34 fps to 40 to 41 fps at 640x480. The flip wait went from a fixed 16.8 ms to 6.8 to 10.3 ms a frame, and the game's wait for the panel from 11 ms to 4 to 7 ms. No flip in 300 went without a signal (`components/devilutionx/port/panel_refresh.c`, `display.c`; 1e1e891) |

The first three do not use the BSP's blit. The four Tanmatsu ports in the
table keep the BSP's blit, as the first six ports do, and on the badge that
matters:

1. **The driver has one callback set, and the BSP holds it.** badge-bsp
   2.0.3 registers `on_color_trans_done = bsp_display_flush_ready`
   (`targets/tanmatsu/badge_bsp_display.c:80-83`), which `bsp_display_blit`
   and `bsp_display_wait` depend on (`:271-309`). Each call to
   `esp_lcd_dpi_panel_register_event_callbacks` overwrites both callbacks
   and the context (ESP-IDF v6.0.2 `components/esp_lcd/dsi/esp_lcd_panel_dpi.c:729-731`).
   Register your own and the BSP's flag is never cleared: the second
   `bsp_display_blit` times out after 1 s and `bsp_display_wait(UINT32_MAX)`
   blocks for ever.
2. **Take the slot back with `-Wl,--wrap`, as GraceLoader does.**
   Wrap `esp_lcd_dpi_panel_register_event_callbacks`, remember the BSP's
   callbacks when it registers, and register IRAM trampolines that call the
   BSP's callback and then yours (nullislandspace/tanmatsu-graceloader:
   `main/display_callbacks.c`, link options in `main/CMakeLists.txt:69-75`;
   89fb785, GraceLoader 2.6.0). A port already links with `--wrap`
   (`scaffold/patching.md`). In a native app your callback can simply be
   `IRAM_ATTR`; GraceLoader's cache check exists only because its apps run
   from PSRAM. The six ports set `CONFIG_LCD_DSI_ISR_IRAM_SAFE=y`, the old
   name of `CONFIG_LCD_DSI_ISR_CACHE_SAFE` (`esp_lcd/sdkconfig.rename:4`).
   With it the driver refuses any callback that is not in IRAM, or a
   context that is not in internal RAM (`esp_lcd_panel_dpi.c:717-728`).
3. **The flip order.** Below chip revision 3, which the badge builds for
   (`CONFIG_ESP32P4_SELECTS_REV_LESS_V3`), `on_refresh_done` comes from the
   DMA interrupt that restarts the refresh with the selected buffer, after
   the restart (`esp_lcd_panel_dpi.c:88-113`). So:
   `esp_lcd_panel_draw_bitmap(panel, ..., back)`, then
   `xSemaphoreTake(refresh_sem, 0)` to drop an old give, then
   `xSemaphoreTake(refresh_sem, pdMS_TO_TICKS(100))`: the old buffer is
   free. Clear the semaphore after the draw, not before
   (nullislandspace/tanmatsu-graceloader `main/graceloader.h:41-53`).
   Retro_Metro clears before the draw
   (`src/boards/metro_p4/display_metro_p4.cpp:284-285`); do not copy that
   order. From revision 3 the callback comes from the DSI bridge's vsync,
   and the header says to wait for two.
4. **Overlap the conversion with the flip.** esp_duke's frame: wait for the
   PPA job of frame N-1, flip to the buffer it filled, convert frame N
   while the flip is pending, wait until the flip has taken effect, then
   start the PPA for frame N, non-blocking, into the buffer just freed
   (`docs/done/T3.5-double-buffering.md:48`, 9adb6b8).
5. **A third buffer** takes `num_fbs = 3` in the BSP configuration. It
   passes through to the DPI driver, which allows up to three
   (`esp_lcd_panel_dpi.c:191-196`). Three RGB565 buffers take about 2.3 MB of
   PSRAM, 0.77 MB more than two.
   Get the pointers with `esp_lcd_dpi_panel_get_frame_buffer(panel, 3, &a,
   &b, &c)`. Do not use `bsp_display_get_framebuffer()` or `_n()` in
   2.0.3: `_n(buffer, ...)` passes `buffer` as the count, so the plain one
   always fails and `_n(2)` writes through a pointer that was never passed
   (`badge_bsp_display.c:323-329`). SynthEngine waits only when the buffer
   it selected last has not yet been picked up, and writes the frame back
   and drops it from the cache before the flip, because the PPA fills
   buffers behind the cache (nullislandspace/synthengine3D `src/se_run.c:156-209`, 9d00f55).
6. **A flip with a one-row region.** `draw_bitmap` with a pointer into a
   driver framebuffer copies nothing, but writes the cache back for every
   full row from `y_start` to `y_end` (`esp_lcd_panel_dpi.c:596-626`).
   esp_duke passes one row, so the flip does not sweep the whole buffer
   (`components/duke_platform/esp_video_out.c:1546-1565`, 47add56). That
   is safe only when the CPU did not write the rest: PPA output is fine; a
   CPU fallback or a letterbox fill needs its own `esp_cache_msync`.

An alternative without `--wrap`: the BSP's tearing-effect semaphore (base
skill, `conventions/display.md`; badge-bsp 2.0.3
`badge_bsp_display.c:71-101,225-261`). Not tried for a flip in a port, and its phase
against the DMA restart is not known. Do not take it as a 60 Hz clock:
tanmatsu-c64 paced its emulator on it, measured 30 signals a second on the
badge, and ran at half speed until a timer took over (badgeteam/tanmatsu-c64
f8f78a4).

SynthEngine waits on the refresh on the badge, but publishes no
before-and-after numbers. tanmatsu-devilutionx was the first native port
with the BSP blit to try it, and measured it (table above). What it does,
in one file to copy (`components/devilutionx/port/panel_refresh.c`, MIT,
1e1e891):

- `__wrap_esp_lcd_dpi_panel_register_event_callbacks` keeps the BSP's
  callbacks and registers IRAM trampolines. The refresh trampoline calls
  the BSP's `on_refresh_done` (it has none in 2.0.3), then gives a static
  binary semaphore from the interrupt. If the registration fails, it
  registers the BSP's own callbacks, so that the blit still works.
- `display.c` clears the semaphore right after `bsp_display_blit` and
  `bsp_display_wait`, and takes it with a 100 ms time-out before the next
  PPA call into the old buffer. On a time-out it falls back to the fixed
  16.8 ms wait. It logs the average wait and the time-outs every 300
  frames.

The ports at the 34 fps ceiling (Red Alert, System Shock, Descent at 640
wide and up) can take the same file and the same two calls.

**TIC-80 on the badge holds 60 fps with no settle wait at all.** Each frame:
input, the game tick and its sound, an audio write that blocks until the
codec has room (the audio is the frame clock), a blocking PPA call into the
back buffer, `bsp_display_blit` as the flip, swap the pointers. No
`FLIP_SETTLE_US`, no `bsp_display_wait`. Per frame: tick 10.9 ms, present
4.6 ms (annejan/TIC-80 `src/system/tanmatsu/tic80_tanmatsu.c:304-324`,
`display.c:252-262` for the order; `src/system/tanmatsu/README.md:123-131`
for the times; 8c19b30). TIC-80 has no settle time. Its next PPA write
starts about 12 ms after the flip (tick, sound, audio write;
`src/system/tanmatsu/README.md:128-131`), and the panel can still read the
old front buffer for up to 16.7 ms after the flip. Read from the code, not
observed: in some frames the PPA can write the buffer that the panel still
scans. A refresh callback (above) closes that gap. Espressif's Quake and
ESP32_QUAKE2 also flip and start the next frame at once, with no tearing
reported or measured (espressif/esp32-quake `main/display.c`;
alexkid77/ESP32_QUAKE2 `main/display.c:101-146`).

**One TIC-80 change took it from 32 to 60 fps: a PPA write into the
framebuffer in place of a CPU rotate and a copying blit, plus DFS off and a
256 KB L2.** Present went from 14.2 to 4.6 ms, and the game tick from 16.0
to 10.9 ms, because the CPU stopped pushing pixels through the cache. About
two thirds of the gain was the display path; the rest came from the L2
cache at 256 KB and DFS off. The two were not measured apart
(annejan/TIC-80 `src/system/tanmatsu/README.md:139-150`, 8c19b30; the
change itself is 06bb323, which is not on a branch). Inferred, not
measured: the panel driver's PM lock already holds the CPU and APB at full
speed (`storage-memory.md`, Power management), so the L2 is the likely
part. Here the PPA did raise the frame rate: the CPU path it replaced was
thrashing PSRAM.

**A third buffer can also wedge a panel.** On the M5Stack Tab5, a deeper
present queue with triple buffering took the frames drawn from 15 to 30 a
second, and was reverted because the panel froze now and then with no
panic, until a power cycle. The author attributes it to 1280x720 at
60 Hz, about 106 MB/s of PSRAM reads for the scan-out (andjiang0083/retro-go-tab5
`README.md:238-247`). The badge's panel reads about 46 MB/s (480 x 800 x 2
bytes x 60), so the risk should be smaller; test it with long sessions.

**A frame rate above the refresh rate means nothing was waited for.**
winitboonkliang/doom-esp32p4 gives a 70 fps flip rate (its README's term;
DOOM's logic runs at 35 Hz) on a panel of about 69 Hz
(`components/lcd/include/esp_lcd_jd9365.h:113`, e3b8cd3). Its loop flips
straight after the PPA call and counts flips, not frames shown
(`main/doom_port.cpp:95-123`). Show both numbers, as Retro_Metro's
overlay does: "GAME 60 DISPLAYED 52" (`extras/DEVNOTES.md:1313-1324`).

**With two buffers, a frame shown once must be presented twice.** A single
"please wait" frame left the other buffer holding the boot screen, which
flashed during the load (Octo-o-o-o/m5stack_tab5_jinyong:
`docs/HANDHELD_PORT_PLAYBOOK.md:429-434`). Paint loading and error screens
into both buffers, as `layout()` already does for the letterbox.

**Loading, menu and error screens: use unscii-16, doubled to 16x32, not
pax-gfx's Sky Mono.** The owner of these ports compared both and chose it;
Sky Mono (9 pixels high, scaled to 16 or 24) and 8x8 fonts look blocky. It is
by Viznut (http://viznut.fi/unscii/) and in the public domain. Credit Viznut
all the same, in the table's SPDX header, with that link; the owner wants it. `unscii-16-full` holds GPL parts of Unifont: do not take
letters from it. Take the letter table and the drawing code from
annejan/tanmatsu-openttd fee6bef,
`components/openttd/port/app/ottd_font.h` (CC0-1.0) and `ottd_screen.c`
(GPL-2.0-or-later). It writes straight into the panel's buffer; its header
puts pax-gfx at 95 KB for the same job. A line holds 47 letters; a longer one
loses its end with no warning, so read every screen from the panel once
(annejan/tanmatsu-grim 0604e74; on the badge).

## What the PPA costs

| Measured (the author's figures) | Source |
|---|---|
| Rotation is free: 320x200 rot90 10.02 ms against rot0 10.01 ms; 640x480 18.38 against 18.78 | raoulh/esp_duke `docs/done/T0.3-test-ppa.md:65-73` (Waveshare P4 board, 720x1280 panel; not measured on the badge) |
| The input read dominates: 320x200 (125 KB) to 1280x700 took 10.9 ms, 640x480 (600 KB) to 1280x720 18.5 ms. The cache flush was 0.55 ms; writing into the live framebuffer added 0.9 ms | same file, `:75-82` (Waveshare P4 board, 720x1280 panel; not measured on the badge) |
| Fit to four transfers: about 20 ns a pixel plus about 200 MB/s. Going from 32-bit to 16-bit pixels took a frame from 56 to 42 ms, not 28 | nullislandspace/tanmatsu-blinkensisters `PROGRESS.md:24,29-32` (HEAD); the fit is from the message of 040aa6d |
| PPA rotate 21.3 ms against a CPU rotate of 55.5 ms; the CPU loop, striding the destination by a row, missed the cache on nearly every pixel. Its fallback is now tiled 32x32 | tanmatsu-blinkensisters 6521833, b91de2b |

Descent's 800x480 L8 blend takes 7.8 to 8.7 ms. Other full-screen passes in
these projects took 4.6 ms (TIC-80) to 18.5 ms (esp_duke at 640x480 in), and
about 16 ms each in BlinkenSisters (two passes, about 32 ms). The cost
grows with the pixels the PPA reads and writes: esp_duke saw it follow the
input at nearly equal output (`T0.3-test-ppa.md:82`), and BlinkenSisters
fitted it as mostly per pixel, not per byte (040aa6d). Budget for it before
adding a second pass.

- **The scaler is bilinear.** There is no nearest-neighbour setting: the
  driver offers only `scale_x` and `scale_y` (ESP-IDF v6.0.2
  `esp_driver_ppa/include/driver/ppa.h:168-188`), and the SRM "internally
  uses bilinear scaling algorithm" (ESP-IDF v6.0.2
  `docs/en/api-reference/peripherals/ppa.rst:99`). A 2x upscale comes out
  soft (nullislandspace/synthengine3D `docs/ppa.md:70-71`, 9d00f55).
  midworld/gpsp-esp32 uses the PPA only for its bilinear filter
  (`components/gpsp_video/dsi.c:498-540`). Pixel art that must stay sharp
  needs a CPU doubling loop or the text layer below. TIC-80's
  `display.c:42-43` calls its 3x PPA path nearest-neighbour. That conflicts
  with the IDF note and was not checked on the panel.
- **The completion interrupts are on core 0, whoever registers the
  client.** DMA2D allocates every channel interrupt on the core that first
  acquires the pool (`intr_alloc.c:581`, `dma2d.c:437-466`). On the badge
  that is the DPI panel, inside `bsp_device_initialize()` on core 0, when
  the panel driver enables its DMA2D copy (`esp_async_fbcpy.c:79-80`).
  midworld/gpsp-esp32 registers its PPA clients from core 1 for this
  reason and measured 16.35 to 15.89 ms a frame
  (`components/gpsp_video/dsi.c:725-770`, `docs/benchmark.md:264-291`), but
  that board creates its panel itself. On the badge, moving the
  registration does not move the interrupt.
- **The scale-rotate engine converts colour on the way.**
  Nicolai-Electronics/tanmatsu-xtulator feeds ARGB8888 in and gets RGB565
  out in the same call (`main/xtulator/modules/video/sdlconsole.c:99-127`).
- **A scale factor is at most 255 per call.** tanmatsu-c64 stretches a
  one-pixel border line with `scale_y = 255` per call until the rest is
  smaller (badgeteam/tanmatsu-c64 `main/src/GfxP4.cpp:229-260`, 5ef8625).
- **The panel refresh uses PSRAM bandwidth too.** Lowering the DPI pixel
  clock from 80 to 60 MHz (refresh from about 69 to 52 Hz) handed back,
  by the author's estimate, about 37 MB/s. Doom HD went from 32.6-35.7 fps to 34-37 fps, and its PPA
  pass from 25.1 to 24.4 ms (winitboonkliang/doom-esp32p4-hd
  `components/lcd/jd9365_lcd.cpp:108-111`, `README.md:71`). On the badge
  the clock is set in the panel driver that the BSP pins; not tried here.
- **A second core helps little with a pass that is bound by PSRAM.**
  Carmageddon gave half of its 8-bit to RGB565 conversion to core 1: 0.7
  ms saved, not the 2.5 ms of that half (annejan/tanmatsu-dethrace
  NOTES.md, build 49, 1bac2cf; on the badge).
- **Without the PPA the present can cost eight times the game.** TaDoom
  scales and rotates each pixel on the CPU to RGB888 and blits: 80.7 ms a
  frame as built, 59 ms at -O2, next to about 10 ms for Doom's own frame
  (nullislandspace/tanmatsu-tadoom `main/i_video_tanmatsu.c`,
  `I_FinishUpdate()`, 2118383; timed by the tanmatsu-doom session, on the
  badge, the numbers in its NOTES.md).

**A fade to black is one blend.** The picture is the background; the
foreground is `PPA_BLEND_COLOR_MODE_A4` with one fixed alpha
(`PPA_ALPHA_FIX_VALUE`, `fg_alpha_fix_val`) and a fixed black
(`fg_fix_rgb_val`). The foreground's bytes do not count, but the buffer
must be there: width x height / 2 bytes. 400x240 RGB565: 2.8 ms, against
5.5 ms for the CPU's loop, at most one step apart in each colour. Buffers
on 128 bytes; the driver syncs the caches of what it reads
(`ppa_blend.c`). The call was blocking: in the background it could free
the CPU too, which was not tried (annejan/badger-repl `main/main.c`,
`plat_fade()` and its test `fade_test()` at start, dbbed27; on the badge).

## PPA traps

- **A zero block size hangs for ever.** A scale-rotate call that leaves
  `in.block_w` or `in.block_h` at 0 blocks in `PPA_TRANS_MODE_BLOCKING`
  with no error (andjiang0083/retro-go-tab5 4dad4d1).
- **Log a CPU fallback once, loudly.** retro-go-tab5 lost a test round to
  an alignment check that fell back to the CPU while the log said "PPA SRM
  ready" (37392cb). The same commit found blocking PPA calls per block
  into the scanned framebuffer about 25 times slower than the CPU
  transpose. The author attributes it to the PPA competing with the
  scan-out for PSRAM (88 MB/s in the commit, about 106 MB/s in the README).
- **Non-blocking needs a wait before the flip.** tanmatsu-xtulator starts a
  non-blocking scale-rotate and blits the same buffer at once
  (`sdlconsole.c:125-140`). `ppa.h:158`: a non-blocking call returns as soon
  as the job is queued.
- **Never submit from the completion callback.** It runs in interrupt
  context, and the submit path calls task-only FreeRTOS functions
  (`xQueueReceive` and `xSemaphoreTake`, `ppa_srm.c:273,311`;
  `ppa_core.c:431`). A blocking submit also waits with `portMAX_DELAY`
  (`ppa_core.c:430-431,470`). The PPA also keeps no order between client types
  (fill, scale-rotate, blend). SynthEngine serialises them in a pump task
  (nullislandspace/synthengine3D `docs/ppa.md:83-95`). BlinkenSisters later
  found a plain submit-then-wait in the caller a little faster, 33.9 to
  32.0 ms, because it never batched jobs (040aa6d).
- **Let the PPA write only whole buffers.** Handing a result back to the
  CPU means invalidating the range, and an invalidate throws away any dirty
  line in it (tanmatsu-blinkensisters b91de2b).
- **Write back and drop a buffer the CPU draws every frame before the PPA
  reads it.** A buffer around 192 KB stays partly cached between frames,
  and a stale line evicted later overwrites what the PPA wrote
  (synthengine3D `docs/ppa.md:118-150`).
- **`rgb_swap` is ambiguous** (`ppa.h:176`: "ARGB becomes BGRA, RGB becomes
  BGR"). BlinkenSisters rotates a test pattern both ways at start-up and
  keeps the setting that matches the CPU path byte for byte (6981f3f).
- **`tpk_display_init()` twice registers a second PPA client.** The port
  kit has no deinit: a picker that draws before the engine starts the
  display once, and only when it has something to show (tanmatsu-doom
  `main/game_picker.c`; tanmatsu-port-kit `tpk_display.c`, ae58c7b; from
  the code).
- **`num_fbs = 1` saves 768,000 bytes of PSRAM, from port kit 0.2.1 on.**
  `tpk_display` draws into the buffer on screen, right after the panel's
  refresh; a picture may show a seam while it changes. On the badge the kit's
  example keeps 60 pictures a second, with 32,283,712 bytes free instead of
  31,515,696 (annejan/tanmatsu-port-kit a3ec759). An older kit asks the
  driver for two buffers, is refused, and makes a scratch buffer of the same
  size: nothing is saved, and each picture is copied once more.
- **`tpk_display_present_async()` makes its task at the first call.** When
  internal RAM is short by then, the creation fails and every present runs
  on the caller's thread, with a warning each frame: 2750 warnings in one
  run and about 9 ms a frame lost. Present one picture right after
  `tpk_display_init()` (tanmatsu-port-kit `tpk_display.c:446-452`;
  annejan/ponycamp-demo-2027 `main/main.c`, 2ba7468; on the badge).
- **Skip an item with alpha 0.** A demo's overlay counted 2 to 5 PPA
  failures a run from the moment its fades came in; it now returns before
  the scale-rotate call when the alpha is 0 (annejan/ponycamp-demo-2027
  `main/ppa_overlay.c:79`, 78c60a4; the failures on the badge, the cause
  not checked).
- **The PPA driver syncs whole pictures with interrupts off.** The
  scale-rotate call writes its input back and drops its output window from
  the cache (`ppa_srm.c:263,269`, ESP-IDF v6.0.2), about 1 ms for a write-back:
  enough for a late refresh. Set the chunked write-back in every new port
  (`scaffold/sdkconfig.md`); it cuts the first of the two only. A flip with a
  one-row region (point 6 above) avoids the same sync in `draw_bitmap`.

## 8-bit games: convert through a table

**Small frames: a CPU loop is enough.** Keep the 256-entry RGB565 table in
internal RAM, put the loop in IRAM, and read four pixels with one 32-bit
load: the output picture is in PSRAM (and the input too for frames above
400x240), so the number of accesses is the cost. Rebuild the table on a
palette change, not per frame. Measured: 2.1 to 3.2 ms at 320x200 and 13.5 to 14.4 ms at 640x480 (Duke3D), 17 ms at 800x480
(Descent, Shadow Warrior), 1.5 to 2.2 ms at 320x200 (Supaplex, by its port
session; `port/sp_video.c`, `convert()`). In Descent the four-pixel loop took 17.2 ms
against 20.5 ms for one pixel at a time. tanmatsu-duke3d:
`port/sdl12_video.c`, `convert()`. Mark it `noinline` too, as
tanmatsu-shadowwarrior does: inlined into a flash function, `IRAM_ATTR`
does nothing (not measured).

**Large frames: let the PPA blend engine read L8 through a colour table.**
ESP-IDF's driver does not offer this (a TODO in `ppa_blend.c`).
tanmatsu-descent carries a project component named `esp_driver_ppa` (System
Shock has a copy too, 63c074e), a copy of
v6.0.2's driver, which replaces IDF's by name (with another ESP-IDF, make the
copy anew from its driver: `scaffold/size-and-make.md`). The patch is one function,
`void ppa_blend_set_l8_clut(const uint32_t *clut)`, and a few lines in
`ppa_blend_transaction_on_picked()`: while a table is set, a blend input
declared `PPA_BLEND_COLOR_MODE_A8` is read as L8 (rx colour mode 4) and the
256 ARGB8888 entries are loaded into the PPA at the start of each blend.

| Measured | CPU loop | PPA L8 blend |
|---|---|---|
| Descent, 800x480 | 17.1 to 17.3 ms (title 21.8 fps) | 7.8 to 8.7 ms (title 24.6 fps) |
| System Shock, 640x480 | 13.95 to 14.23 ms | 5.57 to 6.57 ms (summarised as 14.0 to 6.1) |
| Red Alert, 640x400 | 16.0 to 16.4 ms | 5.7 to 6.0 ms (34 fps) |

How to call it (tanmatsu-descent: `port/sdl12_video.c`, `SDL_UpperBlit()`,
3ec8053):

1. Register a second client with `oper_type = PPA_OPERATION_BLEND`.
2. Set `in_bg` and `in_fg` to the same 8-bit frame, both `blend_cm =
   PPA_BLEND_COLOR_MODE_A8`. `pic_w` is the row length in bytes.
3. Set `out` to the RGB565 picture, `blend_cm = PPA_BLEND_COLOR_MODE_RGB565`,
   `buffer_size` rounded up to the L2 line (64, or 128: step 3 of "Scale and rotate with the PPA").
4. Set both alpha modes to `PPA_ALPHA_FIX_VALUE` with value 255, mode
   blocking. The output is then the foreground colour.
5. Call `ppa_blend_set_l8_clut(table)`, `ppa_do_blend()`,
   `ppa_blend_set_l8_clut(NULL)`. On an error, unregister the client and use
   the CPU loop from then on.

- Table entries are `0xFF000000 | r << 16 | g << 8 | b`.
- The table must stay valid until `ppa_do_blend()` returns. Keep it in
  internal RAM (`DRAM_ATTR`): the driver can start a transaction, and so
  load the table, from its interrupt. System Shock does this
  (tanmatsu-shockolate: `port/sdl_video.c`, `blend_clut`; 4997e4c). Descent
  passes a heap block and also ran.
- Two PPA passes are needed. The scale-rotate engine has no L8 input and the
  blend engine cannot scale.
- After adding the component folder, force a CMake reconfigure. Seen once,
  not confirmed: the build kept IDF's driver until then (Descent session).
- The copy is Apache-2.0 and must follow IDF by hand.

**Moving a CPU conversion to core 1 gives nothing.** Descent tried it: the
game core copied the canvas and core 1 converted. Title screen, from the log:
46.0 ms a frame before (28.8 game, 17.1 conversion), 44.8 ms after (35.0
game, 9.8 copying), and the conversion took 27.2 ms on core 1. In a level
the frame stayed at about 71 ms. Both cores share the PSRAM bandwidth, so
the game slowed down by what the conversion took off it (tanmatsu-descent:
`port/sdl12_video.c`, file header; the experiment itself was not committed).
Doom HD on another P4 board found the same: converting on core 1 while the
PPA ran took the conversion from 10 to 16 ms, "the PSRAM bus is the
bottleneck" (winitboonkliang/doom-esp32p4-hd `main/doom_port.cpp:180-184`).

**When the CPU writes pixels into PSRAM, write through the uncached
alias.** Address plus `SOC_NON_CACHEABLE_OFFSET`: the writes then do not
throw the game's lines out of the cache, and no write-back is needed
afterwards. In the BasiliskII Mac emulator on the Tab5 that one change raised
the graphics score from 0.398 to 0.492 (amcchord/M5Tab-Macintosh
`EMULATOR_PERFORMANCE.md:476-483`). It fits the CPU palette loop of Duke3D
and Shadow Warrior, which writes a PSRAM picture once and never reads it.
Espressif's Quake tried the uncached alias for the same job, a linear
palette write into the panel framebuffer, and found it slower: "Nope -
turns out this is slower" (espressif/esp32-quake 772cad1, `main/main.c`,
`draw_task()`). Measure before you keep it.

**When the CPU loop must stay, preload the cache.** esp_duke took its 640x480
conversion from 24.2 to 19.8 ms with the ROM's
`Cache_Start_L1_DCache_Preload` for the source and
`Cache_Start_L2_Cache_Preload` for the destination, 4 KB at a time, plus a
PIE kernel. The author calls the preload "the lever". In a cold bench the
plain kernel took 15.3 ms, the byte kernel with the preload 12.4 ms, both
changes 11.6 ms, and PIE alone 16.1 ms (`:75-82`) (raoulh/esp_duke
`docs/done/T14.3-depal-preload-pie.md:66`, 0b1437d). The PPA L8 blend above
is still faster where it fits.

**On core 1, snapshot by DMA and convert by PPA: half the game core's
share, no measured fps gain.** System Shock
(tanmatsu-shockolate: `port/sdl_video.c` and `port/display.c`,
`display_present_render_async()`; 4997e4c). Copy it from there. It joins two
parts that tanmatsu-descent (d123826) also has: the present task on core 1
in `port/display.c`, `display_present_async()`, and the blocking PPA L8
blend in `port/sdl12_video.c`, `SDL_UpperBlit()`. The blend moves into the
present task:

1. The game core copies the 8-bit frame into a snapshot buffer with
   `esp_async_memcpy` (`esp_async_memcpy_install_gdma_axi`, backlog 1, burst
   64; buffer and size must be multiples of 64, else `memcpy`). It copies
   the colour table too and goes on with the next frame.
2. `display.c` gets a render callback:
   `display_present_render_async(picture, render, arg)` stores `render` and
   `arg` next to the picture and notifies the present task. The task calls
   `render(picture, arg)` first, then the scale, rotate and flip. So the L8
   blend from the snapshot into the RGB565 picture overlaps the wait for
   the last flip. The callback gives a semaphore when it has read the
   snapshot, and the game core takes it before its next copy.

The game core's share went from 6.09 ms (blocking blend) to 3.00 ms (the
copy). The frame rate did not measurably rise. One 5 s window in a level
logged 25.5 fps before and 26.7 fps after. Over the first level the range
was 21 to 30 fps before and 19 to 29 fps after. The scenes were not
matched. The game itself (26 to 49 ms) was the limit. One RGB565 picture is enough, which saves 307 KB of PSRAM. The
ceiling at 640x480 did not move (34.7 fps before, 34.6 after).

**Red Alert blends in the present task without a snapshot.** The game
thread copies its 8-bit picture, draws the cursor and calls
`display_present_l8_async(picture, palette)`: 5 to 7 ms a frame. The
present task does the L8 blend, then the scale, rotate and flip
(tanmatsu-redalert: `components/vanillaconquer/port/display.c`,
`present_one()`; 60c5825). The debug build also times the CPU loop once,
at frame 300, for the table above (d6f119b). The log showed a steady 34 fps,
with the present task as the limit: about 29 ms a frame, of which 23 ms is
the scale, rotate and flip, wait included (tanmatsu-redalert issue #4). No
frame rate was logged before the change, so the gain is not known.

**Check the PPA against the CPU in the build, not by eye.** The debug build
converts the first frame again with a plain C loop from the same table and
counts unequal pixels: "PPA L8 against the CPU: 0 of 307200 pixels differ"
(`render_frame()`, same commit).

## A palette change must show without a new frame

Games fade by changing the palette and drawing nothing, so present again
from the palette call. Duke3D holds back one change, because a damage flash
changes the palette and then draws a frame. A second change without a frame
is a fade and shows at once, and so does a single change after 50 ms
(tanmatsu-duke3d: `port/sdl12_video.c`, `SDL_SetColors()` and
`sdl12_video_idle()`, which the event pump in `port/sdl12_events.c` calls
while the game waits).

## A game that counts on the monitor's gamma is too dark

A port has no gamma table to set on the badge, so a call for one (`GLimp_SetGamma()`
in id Tech 3) does nothing. Work the gamma into the textures and into the light when
they load, while the colours still have 8 bits, and before they are cut to 16 or 4
bits. A pixel is texture times light, and the power of a product is the product of the
powers, so both get the same gamma and play costs nothing more. For the light on
figures take the power of the sum of ambient and directed light, not of each alone.
Return to Castle Wolfenstein uses 1.6 (annejan/tanmatsu-rtcw v0.1.0, `R_LightGamma()` in
`renderer/tr_image.c`, `tr_bsp.c`, `tr_light.c` in `patches/engine.patch`; on the badge).

## Resolution, aspect and scale

**Render at the game's own size first.** Pixels cost twice: the renderer
writes them and the conversion reads them. Shadow Warrior in one run: 35 to
43 fps at 320x200, 14 fps at 800x480 (game 51 to 54 ms, conversion 17 ms).
Descent at 800x480: 14 to 16 fps in a level. Diablo in town: 12.5 ms of
game time a frame at 640x480, 25 to 28 ms at 800x480, so 40 fps against 30
(tanmatsu-devilutionx, debug log of build 4; on the badge). Offer larger
modes as a choice.

**Price larger textures before you halve them.** In Forsaken textures up to 256x256 in place of 128x128 cost
0.3 to 0.4 ms a picture, about 1 %, and 2.1 to 2.5 MB, both with smaller copies for far away
(annejan/tanmatsu-forsaken 9032019, `SCOUT.md`, "Speed"; in a simulator that was too kind to
PSRAM, so take it as the least it costs).

**Accept small video modes.** Films often ask for a mode of the film's own
size in the panel's shape (DevilutionX: 320x192 for Diablo's, 400x240 for
Hellfire's). A shim that refuses small modes gets the film drawn small in
the middle; accept them and let the PPA scale (tanmatsu-devilutionx
`port/sdl12_video.c`, `SDL_VideoModeOK()`, b70f8bf; on the badge).

**Offer the screen format the engine's decoders write.** ScummVM's backend
offered RGB555 first, for Z-Vision. Its films are TrueMotion1, which
decodes to RGB565, so every film frame went through a generic per-pixel
conversion and films got "way worse". RGB565 first, RGB555 second, fixed
it; so did building ScummVM's blit and surface files at `-O2`, where `-Os`
had left the pixel-format helpers out of line (tanmatsu-scummvm 75d57ae;
three profiles on the badge, `symptoms/6-slow.md`).
A game made for RGB555 can draw in RGB565 with the lowest green bit left out: the arithmetic on 5 bits a channel stays exact, and
no picture has to be converted (annejan/tanmatsu-dune2000 v0.1.0, `port/d2k_pixel.h`; the pass took 7.8 ms at 640x400 before; on the badge).

**A mode switch allocates first, frees last.** The engine reads its new size
from the surface that the set-mode call returns. If the switch frees the old
buffers and then fails to allocate the new ones, the engine crashes on a size
it no longer has. Make the new screen and pictures first; on failure return
the old surface and stay in the old mode (tanmatsu-duke3d:
`port/sdl12_video.c`, `SDL_SetVideoMode()`, e571d6a). Keep a screen that
lives in internal RAM across mode switches: Duke3D lost its 320x200 screen
for good after a switch, and now keeps one screen for every mode up to
320x240.

| Port | Game picture | Factor | On the panel |
|---|---|---|---|
| tanmatsu-lara | 400x240 (800x480 on F3) | 2, whole numbers only | 800x480 |
| tanmatsu-redalert | 640x400 | 1.1875 | 760x475 |
| tanmatsu-shockolate | 640x480 | 1.0 | 640x480, black left and right |
| tanmatsu-descent | 800x480 (default patched, 0f1de43) | 1.0 | 800x480 |
| tanmatsu-duke3d, tanmatsu-shadowwarrior | 320x200, pixel aspect 1.2 | 2.0 by 2.375 | 640x475 |

- **Whole-number scale.** Use 400x240 when the engine takes any size: it is
  exactly half of 800x480.
- **Fractional scale** is for fixed sizes. Red Alert's 640x400 has no whole
  factor above 1 that fits, and 1.1875 leaves 20 pixels at each side.
- **Set the pixel aspect before the picture size.** In the port kit,
  `tpk_display_set_pixel_aspect()` only counts at the next
  `tpk_display_init()` or `tpk_display_set_picture_size()`. Master of
  Orion's first build called it after and showed 320x200 as 760x475, with
  square pixels (annejan/tanmatsu-moo `components/oom/port/hw_video.c`,
  969ab2c; on the badge).
- **Non-square pixels.** 320x200 and 640x400 were drawn for a 4:3 monitor:
  pixels 1.2 times as tall as wide. Pass that to `display_set_pixel_aspect()`
  and the PPA scales the height by more (tanmatsu-duke3d:
  `port/sdl12_video.c`, `pixel_aspect_of()`). Check what the engine assumes
  per mode. Duke3D's engine draws every mode for 4:3, so that port does not
  list 400x240 or 800x480. Shadow Warrior's draws those for square pixels.
  tanmatsu-redalert keeps square pixels at 1.1875, as the Windows 95
  version showed 640x400. The PPA cannot fill the panel with 1.25 by 1.2:
  1.2 is not a sixteenth. The closest fill is 1.25 by 1.1875 (800x475),
  with pixels 5% wider than tall, which no original version had
  (tanmatsu-redalert issue #1, closed). Dune 2000 offers it beside 760x475 and 800x480 one to one, by
  `tpk_display_set_pixel_aspect(0.95f)` (annejan/tanmatsu-dune2000 v0.1.0, `badge/d2k_badge.cpp`; on the badge).
- **An engine that redraws in square pixels needs square pixels.**
  OpenXcom draws the globe round in square pixels, so the DOS shape (1.2)
  makes it 20% taller than wide. tanmatsu-xcom shows 320x200 as 760x475 by
  default; Fn + A cycles to the full panel and to DOS 4:3. The human liked
  square best (on the badge). A switch at run time redoes the layout on the
  present task: `display_relayout()` sets a flag that `present_now()`
  checks, so no frame is drawn with half of it. Present again when the game
  draws nothing (tanmatsu-xcom `components/openxcom/port/display.c:89-90,313-322`;
  `port/sdl12_video.c`, `sdl12_video_cycle_aspect()`, `sdl12_video_idle()`;
  f5e3dd7).
- **A renderer of your own can choose the size for each picture.** The
  PPA scales each call by its own factors: 320x192 by 2.5 and 400x240 by 2
  both fill 800x480. The PonyCamp demo draws its crowded camera shots at
  320x192, so the size changes at a cut only: 50 to 40 ms in the worst
  shots. With the port kit: `tpk_display_present_async_sized(picture,
  width, height, stride)`. The size goes through the mailbox with its
  picture, each size is scaled to fit the panel by itself, and the present
  task paints the letterbox when the picture's area changes
  (annejan/tanmatsu-port-kit `components/tpk_display/src/tpk_display.c`,
  3c927b8; 320x240, 160x120 and 320x200 in turn at 60 frames a second, on
  the badge). Before that commit the kit held one size for all pictures,
  read when the PPA call was made, so the demo wrapped
  `ppa_do_scale_rotate_mirror` (`-Wl,--wrap`) and put the picture's own
  size and scale in (annejan/ponycamp-demo-2027 `main/ppa_overlay.c`,
  `__wrap_ppa_do_scale_rotate_mirror()`, 1fe6cdf; build 32,
  on the badge).
- **A texel can hold two lights.** A is the light that is always there, B a
  second group; a pixel is `A * ka + B * kb`, with one `ka` and `kb` for
  the whole picture. A flash of fireworks or a light on the beat then costs
  no light sum for each pixel. B's colours cannot change while it plays:
  for LEDs that go round the rainbow the same surfaces are in three
  textures with B's hue turned, and the story swaps the texture on the beat
  (annejan/nurd-and-new-2026 NOTES.md, "The renderer's rules"; `src/stage.c`).
- **A mirror is a small second picture, not a second scene.** The panes of
  a tile go into a depth buffer of their own; the mirrored actors are drawn
  by the same loops into a second tile picture that is open only where a
  pane shows, and that goes over the tile. Pale streaks that move half as
  fast as the camera tell the eye that there is glass. Cost: about 1.2 ms a
  picture on each core for the panes and 1 ms for the mirrored actors;
  version 0.2.0, with the panes only, holds 30.8 fps over the film (annejan/nurd-and-new-2026 `src/stage.c`, `draw_glass()`,
  `sheen()`, c6776da and 646c6fd; on the badge).
- **Water and a wet street are a pass over the finished picture.** PonyCamp's
  lake: each column mirrors what stands above its far shore, moved by
  ripples, darker, with a little of the water's own blue (annejan/ponycamp-demo-2027
  `src/stage.c`, `mirror()`). Nurd & New's street: for a ground pixel the
  mirrored ray goes to the wall across or to the sky, that point is put
  back on the screen, and its pixel is mixed in, most where the eye looks
  flat along the ground and where a 64x64 puddle map says so (annejan/nurd-and-new-2026
  `src/stage.c`, `wet_street()`, 500aba3; on the badge). Where the ground
  shows comes from the depth buffer: a block of 2x2 pixels whose depth is
  the plane y = 0. Cost: 1.5 ms a core at 400x240, 0.9 at 320x192. Neither
  draws a triangle twice.
- **An effect added to the picture must leave key-colour pixels alone.**
  PonyCamp draws its water as a key colour (`0xF81F`) that the mirror
  replaces later. The glow was added to it, so the mirror no longer found
  it: purple in the pond, 1233 pixels at 132 s. Pixels with the key are
  now copied as they are, and the copy's self-test has the key in a
  quarter of its pixels (annejan/ponycamp-demo-2027 `src/stage.c`, 8c5bf93,
  v0.2.42; the human saw it on the badge in v0.2.41).
- **Clear a tile's colours too, not only its depth.** A pixel between two
  triangles kept another tile's old colour. Cost in PonyCamp: 32.57 to
  32.90 ms as shown, 37.99 to 38.34 at 400x240 (annejan/ponycamp-demo-2027
  `src/stage.c`, `draw_tiles()`, a0b5822; found in Nurd & New; on the
  badge).
- **Thin additive smoke in RGB565 turns green.** At a low strength the 6
  bits of green outlast the 5 of red and blue. Give such a colour less
  green than grey: 0.84, 0.75, 0.87 (annejan/nurd-and-new-2026
  `src/story.c`, the carbide's smoke, v3.0.1; on the PC).
  Many blended layers turn yellow when each is cut off to 565, because blue
  loses most. Add a half before the cut (annejan/tanmatsu-descent3 d77f087, `over_c()` in
  `d3_raster.cpp`; PC only). Red and blue go in one multiplication, k from 0 to 64:
  `((d & 0xf81f) * (64 - k) + (s & 0xf81f) * k + 0x10010) >> 6 & 0xf81f`; green the
  same with 0x7e0 and 0x400 (annejan/tanmatsu-masagin `main/raster.c`, `mix()`).
- **Many single edge pixels in one row: draw them as a row.** Write how much of each pixel is covered
  to a row of amounts, then mix the whole row by eight. Compared with one by one it wins from about
  one edge in two blocks of eight on, and loses for long full runs, which are a plain copy. Decide by
  the height of the edges, not by their number: a round shape has many tiny edges in one row. One
  scene went from 62 to 52 ms (tanmatsu-masagin b5c351f, `main/raster.c`, `rows_by_part()`,
  `narrow()`; that number in the simulator, the whole on the badge, below).
- **Count what the drawing program exported before you make triangles faster.** Masagin's gradients came
  as slivers: 17,109 triangles were 3,763 areas with one plane of colour within 1/255; in the worst
  shape 1,520 were about 115. They are joined into convex areas while the show is opened (1.2 s of one core),
  and drawn past the shape's edge where its own outline masks them (`patches_make()`). Keep the box around all that wrote a mask
  too, with a flag for each strip: shapes under an empty part of it were still drawn. With these two, the edge rows
  above, opaque shapes painted only where they show and the timer flip below, the whole show went from 34.8 to 39.95
  pictures a second and its slowest scene from 17.1 to 25.5 (tanmatsu-masagin 4dfc4d4, `main/raster.c`,
  NOTES.md "Builds"; on the badge, all parts together). In the simulator the joined areas
  were the largest part. Stepping in whole numbers for float gained nothing, nor did
  `-fsched-pressure`, `-fira-loop-pressure` and `-fno-tree-loop-distribute-patterns` (0.2%).
- **A flying camera sees through a wall with the corners of its near
  plane.** With the near plane at 0.25 m and a view 90 degrees wide the
  corners reach a wall at 0.32 m. Keep the eye 0.43 m off every surface
  (annejan/nurd-and-new-2026 `src/story.c`, `air[]`; played on the badge).

### A whole multiple with the port kit as it is

Offer the panel the picture with black lines around it, as many as make 480
a whole multiple (240 lines for a factor of 2, 160 for 3): the kit then finds
the factor itself. A pointer into the middle of a picture is fine for the PPA
when every line start stays 64-byte aligned (320 RGB565 pixels are 640 bytes,
ten cache lines). Ask the busy check with that same pointer (annejan/tanmatsu-picodrive
`main/main.c`, `show_game_pic()`; on the badge).

## Look for a wide mode before you plan 640x480

An engine that can show more of the scene fills the panel 1:1, with no scaler and
no black bars, and may cost little. Little Big Adventure 2's community port has
such a mode: 800x480 costs 0 to 10% more than 640x480 (annejan/tanmatsu-lba2 18026af,
`SCOUT.md`; an estimate from a simulator on the PC).

## Sharp text over a scaled picture

**Draw text at panel resolution in its own layer.** At 400x240 the glyphs
lost half their texels and were then doubled. OpenLara now draws text into
an 800x480 RGB565 layer filled with a key colour (`0xF81F`) and tracks the
box that was drawn. After the PPA pass, the present task copies only the
pixels of that box that are not the key colour into the framebuffer, with
the same rotation mapping, so a little text costs little. Use two layers,
one per picture, and clear only the old box. Known limit: the text does not
darken in a fade. tanmatsu-lara: `main/display.c`, `compose_overlay()`;
`main/display.h`, `display_overlay_t` (f15b3e5).
Glest needs no layer: its panels, letters and icons are a list of draw calls,
played on the panel's own buffer after the 400x240 game was doubled
(annejan/tanmatsu-glest ffd9712, `components/glest/port/gd.h`, `gd_play()`; on
the badge).

**A pax-gfx font without pax-gfx.** Draw each character once on the PC with pax-gfx
itself and keep the pixels as a table of 4 bits each. At the font's own size the
result equals pax-gfx to the pixel (0 of 307,200 differ in a page of rows); at
another size only letter edges differ. Keep the advances in eighths of a pixel:
rounded for each letter, a title came out 5 pixels short over 13 letters. Build
pax-gfx on the PC with `-funsigned-char`, or it loses every character above 127
(annejan/tanmatsu-port-kit 833b136, `components/tpk_menu/tools/make_font.c`;
PC only). DOSBox's release build got smaller with this menu, a list and
error pages in place of its pax-gfx pages: 2,716,240 to 2,667,024 bytes (annejan/tanmatsu-dosbox f242ab0).

**A menu needs no picture of its own.** With three pictures the engine lends the menu one that the panel does not
show. With one, the menu draws over it while the engine is parked, and the engine draws all of it again after.
In DOSBox the free PSRAM was the same before and after the menu, 8.5 MB and 1.2 MB in its two engines
(annejan/tanmatsu-dosbox f242ab0, `components/dosmenu/pages.c`, `dbp_video.cpp`, NOTES.md; on the badge).

**Draw only what changed, with pictures that take turns.** With two or three
buffers each picture is some steps behind, so "what the last page showed" is the wrong
memory. Keep a sum of the contents for each row and bar of each picture, and draw
the ones whose sum differs. A step in a list was then 47,045 pixels against 409,079
for the page. Let a build switch compare every picture drawn in parts with the
page drawn anew (the same commit, `src/tpk_menu.c`, `show()`; PC only).
On the badge PicoDrive's build of this menu took 2.8 to 6.3 ms a picture on average and
10.9 ms at most, for a whole page (annejan/tanmatsu-picodrive 888f6ad, NOTES.md, "The
menu on the badge").

**Three rules for a list in a menu** (the same menu):

- Repeat a held key by time, not by pictures: after 350 ms, every 90 ms, and every
  35 ms from 1.2 s on. Down held for 3 s then went 61 rows on the PC and on
  the badge (the same NOTES.md).
- Keep a place for each list, by its title and length. With one place for all,
  a long page moved when the player came back from a short list under it (3604cde; PC
  only).
- A click on a row at the edge must not scroll the list to show the rows
  beyond it, or the second click lands on another row (25c2482; PC only).

**A pax pause screen over a PPA picture.** When the PPA writes the game
straight into the panel framebuffers, the pax buffer has no frame under
an overlay. On pause, copy the front panel buffer into the pax buffer
once, with `esp_cache_msync(..., ESP_CACHE_MSYNC_FLAG_DIR_M2C)` before the
CPU reads what the PPA wrote; on resume, clear both panel buffers, or the
overlay text stays in the borders the game does not draw
(badgeteam/tanmatsu-nofrendo `main/nofrendo/src/esp32/mipi_gfx.c`,
`mipi_copy_screen()`, `mipi_cls()`; `main/nofrendo/src/nes/nes.c`,
`system_video()`; 3ba8af2, on the badge).

**An overlay through the PPA after the scale.** Scale an ARGB8888 picture
into a scratch buffer, then blend it onto the RGB565 framebuffer in
place: 4.37 ms a shown frame on the present task for 1.4 items a frame,
the largest a 560x206 picture drawn at up to 420x154, with no failed call
(ponycamp-demo-2027 `main/ppa_overlay.c`,
`bench/2026-12-14-build4-show-log.txt`; on the badge).
That overlay leaves out a picture that stands one pixel over the panel's
edge, without a word: its box test returns before the PPA call. Let the PC
build of the show say so, with the time and the box (annejan/nurd-and-new-2026
`main/ppa_overlay.c`, `desktop/story.c`; on the PC).

**A 3 x 5 pixel font needs wider M, N and W.** At 3 dots wide "GAME
OVER" reads "GAHE OUER" and "NEW" reads "NEH": give those letters 4 or
5 dots. Look at the picture, not at the bitmap (annejan/nurd-and-new-2026
`src/arcade.c`, `glyph()`, v3.0.1; on the PC).

## bsp_display_blit returns early

The rule is in the base `tanmatsu` skill (from badge-bsp 2.0.1: call
`bsp_display_wait()` before the buffer is freed or written again). What is
new for ports: a flip into the driver's own framebuffers completes at once.
Error and loading screens drawn with pax-gfx into a temporary buffer must
wait, then free. tanmatsu-lara: `main/main.cpp`, `draw_screen()` (e42255d).

**Do not let pax draw turned.** In a pax buffer set to the panel's rotation,
every line pax draws runs down a column in PSRAM. In annejan/konsool-HID a
repaint of the whole 800x480 24-bit screen took about 450 ms, and one card
on it 40 to 85 ms; the blit took under 1 ms ("Slow frame" in
`main/main.c`, 50289bd; on the badge). The fix, for a menu or a UI as for
a game: pax draws upright into an 800x480 PSRAM buffer
(`heap_caps_aligned_calloc(128, ...)`), one PPA call turns it by 270
degrees into the back panel framebuffer, and the blit swaps without a
copy, as above. Each part of the screen clears and redraws only its own
area when its values change; a host test compares a partial redraw with a
whole one, 0 pixels differ. The human: "this does feel a lot better"
(konsool-HID `main/main.c`, `main/screen.c`, `tools/screenshot/screenshot.c`
`check_partial()`, debf238; on the badge).

## A landscape from a height map, without triangles

A voxel-space landscape draws 400x240 at 30 pictures a second on both
cores: a 1024x1024 map of 16 bits in PSRAM with two smaller levels, 400
columns of up to 400 steps, strips of 16 columns made in internal RAM. A
table of the largest heights in tiles of 8x8 lets a column jump over
hidden land; smooth land near the eye (height and colour between four
texels for the first 100 texels) costs about 35% more. Land time in the
finished film: at most 22.9 ms a picture, the film's worst second 27.4 ms
(annejan/tanmatsu-first-light `src/land.c` and NOTES.md, runs of 03:24, 03:40 and
06:50; 4f57bbc; on the badge).

## Strips straight into the panel's framebuffers, without the PPA

A renderer of your own can turn the picture itself. Unbroken draws 800x480 in
strips of 16 columns in internal RAM, on both cores, and writes each finished
strip turned into one of the panel's three buffers: picture (x, y) is word
`x * 480 + 479 - y`, as the PPA gives with 270 degrees. With 7 bits of cover and 7
of colour as the index of one table, a pixel is one lookup, and all 750 cells of
16x32 take 7.6 ms. Cells that are empty now and were empty before are left alone. There
is no PPA pass and no picture beside the panel's buffers in PSRAM
(annejan/tanmatsu-unbroken 93b41ee, `src/line.c`, `colours()`; on the badge, in a
silent test build; the panel's buffer read back is the PC's picture).

**Draw a picture for the refresh on which it will be seen, and hold it until
then.** Choose 1, 2 or 3 refreshes a picture for each scene. In Unbroken 4 of 5,877
pictures were late, at 60 and mostly 30 a second (`main/panel.c`, `film_pace()` in
`src/film.c`, same build; not compared with drawing as fast as possible). It suits
a film, not a game: holding a picture adds delay after a key.
Do not let the longest picture decide how long the next ones are held. After one of 220 ms
Masagin held each for up to 14 refreshes and gave back one at a time: seven seconds at 4 to 7
pictures a second, where drawing took 30 to 70 ms. First it took the second longest of the last four
(annejan/tanmatsu-masagin 1735764, `main/main.c`, `pace_next()`); now it goes by the mean, and no picture
counts for more than five refreshes. Without that limit one picture of 1.7 s held each next one for 103
refreshes (4dfc4d4 and 1596e8a; on the badge; with the limit the whole show ran at 40.0 pictures a second, 6 late of 18,978).

**With three buffers, a finished picture waits for its refresh by a timer**, and the drawing task begins the next
at once. A drawing task that waits gives the third buffer away. The timer's callback starts again 0.5 ms later when the
refresh before has not begun, and counts late flips: 0 in the whole show (4dfc4d4, `main/panel.c`, `flip_now()`; on the badge).

**A loading bar beside a job of low priority takes that job's time.** At the full rate loading took 3.7 s, at ten bars
a second 3.0 (1596e8a, `main/main.c`; on the badge).

The next picture's script can then run on one core while both draw this one, because its time is settled
one picture ahead. Compare by the refresh that was planned, not by the clock, which differs by
microseconds from call to call, and work the script out again when the plan is missed (annejan/tanmatsu-masagin
a300cf5, `main/main.c`, `main/draw.c`, `draw_next()`; on the badge, its own
gain not measured).

**Sums of signed areas fit in 16 bits.** With 2048 for a full pixel there is room for 15 layers
of one shape in one drawing command: count the depth over the whole show first (9 in Masagin). That
halved the hottest table in the chip's memory, gave each core a third strip buffer, and lets vector
code do eight pixels at a time. Then look at everything that counted on the old number: the DMA's queue
held two copies, and the core copied the third strip itself, with an error line each time (ba432e5,
`main/raster.c`, `FULL`, NOTES.md; same branch; on the badge).

**One way of filling does not suit all shapes.** A few long edges in a strip are fastest with a mark
for each touched pixel, hundreds of short ones with a plain sum over whole rows, eight pixels at a time. Count a shape's pieces
while they are cut into strips, and choose for each shape and strip (from 48 pieces up here,
and only for the kinds of fill that have a vector loop). One scene
went from 45.4 to 28.9 ms a picture, in a run that also had the third strip buffer and still had the vector
fault of `scaffold/toolchain.md`; the repaired loop was as fast in the stress test (`main/raster.c`,
`DENSE`, `SCOUT.md`, "Third run"; same branch; on the badge).

**An effect of 7 ms can cost half the pictures**, because a picture stays for whole refreshes of
16.7 ms. Masagin's glow takes 6 to 8 ms, and one scene went from 52 to 30 pictures a second; yet the
slowest second was the same or better in all seven scenes that have it. So judge by the slowest
second and by eye, not by the mean only (6640403, `SCOUT.md`; on the badge, other parts of the
renderer got faster between the two runs). Where only some scenes can pay, switch at a cut, and fade
elsewhere (`main/glow_when.h`).

**id Tech 3 cuts shadows and marks out of the map again in every picture.** Keep the polygons while the
place stays the same, and make none for figures out of view: `R_BoxSurfaces_r` went from 2,142 to 711 lines of cache a
picture on the PC (annejan/tanmatsu-eliteforce v0.1.0, `tr_marks.c` in `patches/engine.patch`). With five other
repairs of that build the slowest mission went from 9.0 to 12.0 pictures a second on the badge.

**Fog by distance needs no place in the drawing loops.** One pass over a strip's depth does it, after all that hides what is
behind it: tiles that are near are left out, and one where the fog is nearly even gets one value. Only see-through
things take the fog at their corners. Mind a depth of 0, which means "far" and also "nothing drawn here": a tile with such a
hole must not be left out, or the trees in front of the sky lose their fog. Median pictures a second with fog and
without, by script on the badge: `chateau` 32.5 and 37.7, `escape1` 24.6 and 28.9, five other levels 0.3 to 2.6 less,
`dark` 9.5 both (annejan/tanmatsu-rtcw v0.2.0, `fog_over()` in `components/softgl/raster.c`, README.md, NOTES.md, "Fog").

**A blur over strips needs its neighbours.** Let the two cores start at the two ends of the
picture and meet: each then has both neighbour strips itself, but for the place where they meet, and
there is no second pass over PSRAM (the same, `main/draw.c`, `glowing_strips()`; on the badge).

**A strip drawn in internal RAM and copied by DMA pays only where most of it
changed**, because the copy takes the whole strip. Little Big Adventure 2 with it,
without it and with it again: 38.6, 33.6 and 41.8 pictures a second on an island,
but 25.7, 27.4 and about 24 in a harbour. Compare all three in one place, not in two scenes
(annejan/tanmatsu-lba2 05673a8, NOTES.md, "Result, 2026-12-28"; on the badge, one run;
the cause is likely, not proved).

## Log the frame split from the first build

**Every 5 s, log fps, picture size and three times: game, conversion,
waiting for the panel.** Take the time before the conversion, after it, and
after `display_present_async()` returns. "Game" is the rest of the frame.
Compile it out of release builds. tanmatsu-duke3d: `port/sdl12_video.c`,
`present()` and `SDL_UpdateRect()`; tanmatsu-descent: `port/sdl12_video.c`,
`SDL_Flip()`.

| Reading | Meaning | What to do |
|---|---|---|
| Waiting above 0, game small | present ceiling | Duke3D shipped at about 45 fps; a flip on the panel's refresh may lift it ("Past the ceiling": Diablo went from 33-34 to 40-41 fps at 640x480 on the badge; not tried in Duke3D) |
| Waiting above 0, conversion in the present task | the present task | Red Alert at 34 fps. Overlap the conversion with the flip ("Past the ceiling", step 4) |
| Conversion 14 to 17 ms | CPU loop on a large frame | PPA L8 blend |
| Conversion small, waiting 0, game large | the renderer | lower the resolution, then profile the game |
| Game grows when work moves to core 1 | PSRAM bandwidth | move the work to DMA or the PPA, not to a CPU loop |

**With a triangle list of your own, log the most triangles in a picture and how many were lost.** A size
copied from a sibling can be too short: Descent 3's list holds 2,600, and Forsaken needs up to 3,190
from inside its rooms (3,166 seen on the badge, with a list of 4,500 and none lost). Measure it from places
where a player can be: a camera outside the walls asked for 9,200 (`diagnostics.md`, "A tour of every scene";
annejan/tanmatsu-forsaken aab734e, `components/forsaken/port/draw.c`, `run.c`).

## A wide view without loss at the top and bottom

An engine with a fixed sideways view angle loses the top and bottom in a
wide picture. Keep the focal length of the 320x200 picture and add the
sides: 400x200 on the badge. The proof: the middle 320 columns are nearly
the same as before (annejan/tanmatsu-jediknight 5ac39c9; on the
badge).

With the DOS shape of the pixels (1.2 times as tall as wide) 400x200 is the
widest picture for a 320x200 game: a quarter more view at the sides, and the
things on the screen keep their shape. By the arithmetic it is 800x480; the
PPA's steps of 1/16 make it 2.0 by 2.375, so 800x475 with five black lines (the
port kit's `fit()`, read in the code). Keep menus, status bar and films 320 wide
in the middle (annejan/tanmatsu-rott 5d643fa, `port/tr_port.h`,
`port/badge/tr_screen.c`; 35 pictures a second, the game's own limit, on the
badge).

## An SDL2 engine can keep its renderer calls

An engine that draws through `SDL_Renderer` (copies, fills, lines) does
not need a rewrite to a frame buffer. Put the calls of a frame in a list
and draw the list in bands that fit the cache, on both cores: the picture
is the same (annejan/tanmatsu-openkingdoms bb17e8a and bff9e36; on the
badge).
An engine that writes pixels itself can have such a list one layer lower, at its blitters. Core 1 then draws bands of 40 rows
of the last state while the game makes its next tick; code that asks for the pixels' address gets the picture finished at once.
With RGB565 from the start and less drawn twice, the first mission of Dune 2000 took 18.8 ms a frame and not 36 or more.
A tick with 200 units became slower, 15.0 to 19.7 ms, because both cores now use PSRAM
(annejan/tanmatsu-dune2000 v0.1.0, `0004-draw.patch`, `port/d2k_raster.cpp`, NOTES.md; on the badge).

**Or let each core draw the whole list, cut to its own rows.** It needs no locks and keeps the order, and the row between the
halves moves with the measured times. POSTAL went from 20.1 to 26.3 pictures a second in its first level and from 13.2 to 18.9
in the parade (means of the play, without the load), with other changes in the same build (annejan/tanmatsu-postal v0.1.0 `components/postal/port/pp_draw.cpp`, NOTES.md,
"Badge run 3"; on the badge).

- Make one list for a picture. Drawn in several pieces, one core waits in each piece although both draw for the same time in
  all: 14% of core 0 there. Compare the wait with the times of both cores. The repair, one list that core 1 draws while it is
  still being made, with other changes in the same build, gave 28.8 and 22.1 (the panel's limit there is 30), and
  the wait went from some 6,000 us to less than 720.
- Prove it on the PC with checksums of every picture: a random row between the halves, and the halves in a random order. That
  does not show a race, so run them in two threads under `-fsanitize=thread` as well, and put one race in on purpose
  (`PPHOST_SPLIT` and `PPHOST_THREADS` in `host/host_platform.c`; PC only).

**Turn the sprites, not the picture.** SuperTux made 60 pictures of 800x480 a
second and the panel got 30: the PPA's pass over each finished picture took
longer than one refresh. Its renderer now turns each sprite when it loads and
draws in the panel's order into three panel buffers: 60 on the badge. Only the
functions that take places had to change; checksums of all pictures before and
after prove it (annejan/tanmatsu-supertux `components/supertux/port/sx_draw.c`,
55d9208).

## The P4's other picture hardware, measured

All from annejan/tanmatsu-night-shift `main/hw.c` `hw_bench()`, 2589f35; on
the badge, unless another source is named.

- **PPA fill** beats a CPU fill from about 32000 pixels up, with the CPU's
  write back counted: a whole 800x480 picture takes 2.2 ms against 4.9. A
  call costs at least 0.08 ms, so small rectangles stay with the CPU.
- **DMA copy** (`esp_async_memcpy` on the AXI GDMA): 768000 bytes of PSRAM
  in 5.1 ms with a burst of 128 (12.6 ms with 16), `memcpy` 9.4 ms; the call
  returns after 0.2 ms, so the core draws meanwhile. Settlers II measured
  the same copy at 6.7 ms against 12.6, and 8.4 ms while the CPU draws
  beside it; with a line fence so that drawing does not pass the copy, a
  picture took 10 ms less (annejan/tanmatsu-settlers2
  `port/terrain/badge/terr_dma.cpp`, build 3; on the badge).
- **Hardware JPEG decoder:** 4.0 ms for 800x480, 0.95 ms for 256x256; the
  size of the file hardly matters. Textures and whole backgrounds can stay
  JPEG on the card.
- **Films in a codec that the badge cannot decode** go through that decoder
  too. Grim Fandango Remastered has its films only as 1080p Theora: a script
  makes Motion JPEG in an AVI from the player's own copy with ffmpeg
  (baseline, 4:2:0, sizes a multiple of 16; 51 minutes at 320x240 and 15
  pictures a second are 493 MB). Look at a picture first: these films are
  4:3 inside a 16:9 frame, so the sides are cut off. Open the decoder before
  the engine starts, while there is internal memory (annejan/tanmatsu-grim 40e5a07,
  `tools/films.sh`, `components/scummvm/port/grim_port.c`; PC only).
  Films are large, so make them optional: pass over a film whose file is shorter than its head says,
  which a copy that stopped leaves. Load and save the level before its film, so that who leaves
  in the film loses nothing (annejan/tanmatsu-outlaws 4d10916, `head()` in `ol_film.cpp`, `play_level()` in
  `port/ol_app.cpp`; PC only).
- **Price the engine's own film decoder before you write a player or convert.** Return to Castle Wolfenstein's film
  (RoQ, 512x256, 24 pictures a second, 322 KB a second) plays from the unchanged file with the decoder of the engine. Only the
  way to the screen is new: the original makes a texture of each picture, wider than the port's software GL has, so
  `sgl_film()` scales it straight into the strips. On the badge 4,128 of 4,142 pictures were shown, with 4.2 ms to read and
  20.5 to decode, of the 41.7 that a picture has. Look in the code for the place where the original plays a film: here the
  start of the program (`Com_Init()`), not "New game" (annejan/tanmatsu-rtcw v0.2.0, `components/softgl/softgl.c`,
  `client/cl_cin.c` in `patches/engine.patch`, NOTES.md, "The film").
- **Hardware JPEG encoder:** an 800x480 screenshot in 6 ms (30 to 146 KB).
  Write back and invalidate its output buffer before the call, or zeros from
  the cache wipe pieces of the file (ESP-IDF v6.0.2,
  `jpeg_encoder_process()`).

## An 8-bit engine that goes through a 32-bit surface

A PC engine that converts its 8 bit picture to a 32 bit SDL surface and
then to a texture pays twice on the badge. In OpenFodder the 8 to 32 bit
pass, the clear of the surface and the 32 to 16 bit pass took the main
thread to 78% and the game from 50 to 46 pictures a second at 320x200.
Replacing the engine's draw function at link time (see
`scaffold/patching.md`, "`--wrap` of a C++ member function") with one that
hands the 8 bit pixels and a 256-entry RGB565 table to the platform layer
gave 50.0, with the main thread at 27% (annejan/tanmatsu-fodder `port/of_surface.cpp`,
5749750; on the badge).

## The VGA's 240-line mode counts 480 lines

For a port that reads the VGA's registers: bit 7 of CRTC register 9 doubles
each line, so 480 counted lines are a picture of 240. Divide the split line
by the same number (annejan/tanmatsu-pinball 3b72009, `pb_vga_layout()` in
`components/pinball/engine/pb_vga.c`; PC only).

**Keep the four planes of a planar VGA mode as the four bytes of one 32-bit
word**, for an engine that still writes through the VGA's map mask, bit mask and
latches. A write changes one word through a mask, a copy through the latches
moves one word, and a line lies in memory in the order in which it is shown.
With separate planes each of these goes to four places in PSRAM. Three million
random calls gave the same video memory and picture as the engine's own `vga.c`
(annejan/tanmatsu-hocus 8fecf3f, `components/hocus/port/hp_vga.c`,
`host/test_vga.c`; on the badge a picture of 320x200 takes 2.0 to 2.5 ms to
make; the gain over separate planes was not measured).

## A low frame rate with idle cores is a wait

A wait for the panel in the present call can slow the whole game when the
engine presents while it holds a lock that its timer thread needs:
OpenFodder ran 41 to 45 ticks a second instead of 50, with both cores 70%
idle. Three picture buffers and no wait in the present call gave 50
(`tpk_display.h`: "With three pictures the game always has one to draw
into"). An idle CPU with a low frame rate means a wait, not work: look for
it before any optimising (annejan/tanmatsu-fodder `port/of_tanmatsu.cpp` `ofp_present`,
46c793f; on the badge).

## A resolution choice from the game's own menu, with numbers per mode

DXX-Rebirth's SDL 1.2 "Screen resolution" menu is fed by `SDL_ListModes()`
and applies at once, so a resolution choice needs no menu work: curate the
shim's list. Descent II, level 1, on the badge: 800x480 16 fps, 640x480
20 fps, 400x240 41 fps, 320x240 and 320x200 45 fps; from about 46 fps the
wait for the panel is the limit (annejan/tanmatsu-descent2 `components/dxx/port/sdl12_video.c`
`SDL_ListModes()`, b695ab1; on the badge).

- List only modes whose text is readable. The game has large fonts from
  640x480 up and small ones below, and does not scale them: 640x400 shows
  the small set at 1.19 times.
- The game switches mode by itself: the briefing sets 640x480 and the level
  sets the chosen mode back, so every new game is two switches. The shim's
  `SDL_SetVideoMode()` must take a switch at any time: new pictures first,
  old ones freed last (seven runs' logs; on the badge).
- A free "custom values" field needs the panel's size as its limit, or a
  refused size falls back to 640x480 and saves that without a message
  (b695ab1; built, not run).
