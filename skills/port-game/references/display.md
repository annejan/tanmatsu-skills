# Display: the game's frames on the 800x480 panel

This file covers the video path of a port: which size to render at, how the
Pixel Processing Accelerator (PPA) scales and rotates the picture into the
panel's framebuffers, how 8-bit paletted frames become RGB565, what the second
core can and cannot do, and which numbers to log. Read it before the first
build draws a frame, and again when the frame rate is the problem. Panel
geometry, `bsp_configuration_t` and the `bsp_display_blit` argument order are
in the base `tanmatsu` skill. All six ports use ESP-IDF v6.0.2 and badge-bsp
2.0.3. Paths are relative to the named repository, and `port/` is short for
`components/<game>/port/`. Times are per frame, from debug logs on the badge.

## Pick a present path

| Renderer | Present path | Copy from |
|---|---|---|
| Truecolour software renderer that writes RGB565 | Two RGB565 pictures. PPA scale and rotate on core 1 into the panel framebuffer. Optional sharp text layer. | tanmatsu-duke3d: `port/display.c` (e571d6a), plus `compose_overlay()` from tanmatsu-lara `main/display.c` (f15b3e5) for a sharp text layer |
| 8-bit paletted, frame up to 400x240 | 8-bit frame in internal RAM. CPU table loop on the game core (2.1 to 3.2 ms at 320x200). Then as above. | tanmatsu-duke3d: `components/duke3d/port/sdl12_video.c`, `present()` and `convert()` (frames up to 320x240); `port/display.c`. tanmatsu-shadowwarrior: `port/sw_layer.c`, `setvideomode()` and `convert()` (up to 400x240) |
| 8-bit paletted, 640x400 and larger | PPA blend engine converts L8 to RGB565 through a colour table (blocking, on the game core). Then as above. | tanmatsu-descent: `components/esp_driver_ppa/`; `components/dxx/port/sdl12_video.c`, `SDL_UpperBlit()` |
| 8-bit paletted, large, and the game core is the limit | Game core copies the 8-bit frame with the GDMA. Core 1 does the PPA blend, then scale and rotate. | tanmatsu-shockolate: `components/shockolate/port/sdl_video.c` (not yet published when this was written). Published parts to build it from: tanmatsu-descent, see "On core 1" below |

For a new port, take `port/display.c` and `display.h` from tanmatsu-duke3d:
the newest copy, with fractional scale, non-square pixels and a timer sleep.
Add the text layer from tanmatsu-lara only if the game needs it.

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
   rejects a PPA output buffer that is not cache-line aligned.
4. Register one client: `oper_type = PPA_OPERATION_SRM`,
   `max_pending_trans_num = 1`.
5. Call `ppa_do_scale_rotate_mirror()` with these fields (`present_now()`):

| Field | Value |
|---|---|
| `in.buffer`, `in.pic_w/h`, `in.block_w/h` | the whole game picture, offsets 0 |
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

**The PPA scales in steps of 1/16, each direction by itself.** Round the
factor down to a sixteenth. Add a small amount before `floorf()`: `200 *
1.2f` is a little over 240, and the first Duke3D run logged "1.9375x by
2.3125x as 462x620" where 2.0 by 2.375 fits (tanmatsu-duke3d:
`port/display.c`, `layout()`, 9bae467). Log that layout line once per mode.

## Present from a task on core 1

**Hand the picture to a present task and draw the next frame at once.** The
task (priority 8, core 1, 4096 bytes of stack) waits for a notify, runs
`present_now()` and gives a semaphore. `display_present_async()` takes that
semaphore first, so it returns when the previous picture is on the panel. The
game alternates between two pictures. In OpenLara the present cost on the
game thread went from about 6 ms (commit message, 1a5d4ce) to 0.03 ms (log:
"present 0.03" in a level). tanmatsu-lara: `main/display.c`,
`display_present_async_overlay()`.

- An engine that does not redraw the whole frame needs the previous picture.
  OpenLara copies it when a frame starts without a clear (tanmatsu-lara:
  `components/openlara/src/gapi/sw.h`, `swFreshen()`). System Shock redraws
  only changed parts, so its buffers cannot swap: it uses the snapshot below.
- Call `display_present_wait()` before a mode change frees a picture.
- Do not busy-wait in this task. The first `display.c` busy-waited up to
  11 ms a frame on core 1, where the USB host tasks also run (tanmatsu-lara
  still does). Red Alert replaced that with a one-shot `esp_timer` and a
  semaphore (`sleep_us()`, tanmatsu-redalert 12be5f5). Its dead mouse had
  another cause, so the starvation is a risk, not a measurement.

## The flip wait sets the frame-rate ceiling

**One present cycle is 16.8 ms plus the PPA call, whatever the game does.**
A flip takes effect when the current refresh ends, so the old front buffer
is not written for `FLIP_SETTLE_US` (16800, one 60 Hz refresh) after the
flip. The PPA call starts after that wait, with no vsync signal in use.

| Picture | Ceiling in the log | Line |
|---|---|---|
| 320x200 (Duke3D) | 44.7 fps | "22.4 ms a frame, 16.5 game, 2.8 colour conversion, 3.1 waiting for the panel" |
| 640x480 (System Shock, menu) | 34.7 fps | "game 0.79 convert 5.60 wait 22.42" |

Waiting above zero means the present path is the limit, not the game. Not
tried in any port: a shorter wait, a third framebuffer, or the panel's
tearing-effect signal (see the base skill).

## 8-bit games: convert through a table

**Small frames: a CPU loop is enough.** Keep the 256-entry RGB565 table in
internal RAM, put the loop in IRAM, and read four pixels with one 32-bit
load: the output picture is in PSRAM (and the input too for frames above
400x240), so the number of accesses is the cost. Rebuild the table on a
palette change, not per frame. Measured: 2.1 to 3.2 ms at 320x200 and 13.5 to 14.4 ms at 640x480 (Duke3D), 17 ms at 800x480
(Descent, Shadow Warrior). In Descent the four-pixel loop took 17.2 ms
against 20.5 ms for one pixel at a time. tanmatsu-duke3d:
`port/sdl12_video.c`, `convert()`. Mark it `noinline` too, as
tanmatsu-shadowwarrior does: inlined into a flash function, `IRAM_ATTR`
does nothing (not measured).

**Large frames: let the PPA blend engine read L8 through a colour table.**
ESP-IDF's driver does not offer this (a TODO in `ppa_blend.c`).
tanmatsu-descent carries a project component named `esp_driver_ppa` (System
Shock has a copy too, not yet published when this was written), a copy of
v6.0.2's driver, which replaces IDF's by name. The patch is one function,
`void ppa_blend_set_l8_clut(const uint32_t *clut)`, and a few lines in
`ppa_blend_transaction_on_picked()`: while a table is set, a blend input
declared `PPA_BLEND_COLOR_MODE_A8` is read as L8 (rx colour mode 4) and the
256 ARGB8888 entries are loaded into the PPA at the start of each blend.

| Measured | CPU loop | PPA L8 blend |
|---|---|---|
| Descent, 800x480 | 17.1 to 17.3 ms (title 21.8 fps) | 7.8 to 8.7 ms (title 24.6 fps) |
| System Shock, 640x480 | 13.95 to 14.23 ms | 5.57 to 6.57 ms (summarised as 14.0 to 6.1) |

How to call it (tanmatsu-descent: `port/sdl12_video.c`, `SDL_UpperBlit()`,
3ec8053):

1. Register a second client with `oper_type = PPA_OPERATION_BLEND`.
2. Set `in_bg` and `in_fg` to the same 8-bit frame, both `blend_cm =
   PPA_BLEND_COLOR_MODE_A8`. `pic_w` is the row length in bytes.
3. Set `out` to the RGB565 picture, `blend_cm = PPA_BLEND_COLOR_MODE_RGB565`,
   `buffer_size` rounded up to 64.
4. Set both alpha modes to `PPA_ALPHA_FIX_VALUE` with value 255, mode
   blocking. The output is then the foreground colour.
5. Call `ppa_blend_set_l8_clut(table)`, `ppa_do_blend()`,
   `ppa_blend_set_l8_clut(NULL)`. On an error, unregister the client and use
   the CPU loop from then on.

- Table entries are `0xFF000000 | r << 16 | g << 8 | b`.
- The table must stay valid until `ppa_do_blend()` returns. Keep it in
  internal RAM (`DRAM_ATTR`): the driver can start a transaction, and so
  load the table, from its interrupt. System Shock does this (not yet
  published when this was written). Descent passes a heap block and also ran.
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

**On core 1, snapshot by DMA and convert by PPA: half the game core's
share, no measured fps gain.** System Shock
(tanmatsu-shockolate, `port/sdl_video.c`, local commit 4997e4c, not yet
published when this was written). Build it today from two published parts
of tanmatsu-descent (d123826): the present task on core 1 in
`port/display.c`, `display_present_async()`, and the blocking PPA L8 blend
in `port/sdl12_video.c`, `SDL_UpperBlit()`. Move the blend into the present
task:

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

## Resolution, aspect and scale

**Render at the game's own size first.** Pixels cost twice: the renderer
writes them and the conversion reads them. Shadow Warrior in one run: 35 to
43 fps at 320x200, 14 fps at 800x480 (game 51 to 54 ms, conversion 17 ms).
Descent at 800x480: 14 to 16 fps in a level. Offer larger modes as a choice.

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
- **Non-square pixels.** 320x200 and 640x400 were drawn for a 4:3 monitor:
  pixels 1.2 times as tall as wide. Pass that to `display_set_pixel_aspect()`
  and the PPA scales the height by more (tanmatsu-duke3d:
  `port/sdl12_video.c`, `pixel_aspect_of()`). Check what the engine assumes
  per mode. Duke3D's engine draws every mode for 4:3, so that port does not
  list 400x240 or 800x480. Shadow Warrior's draws those for square pixels.
  tanmatsu-redalert does not do this yet: it shows 640x400 with square
  pixels at 1.1875 (open issue #1).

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

## bsp_display_blit returns early

The rule is in the base `tanmatsu` skill (from badge-bsp 2.0.1: call
`bsp_display_wait()` before the buffer is freed or written again). What is
new for ports: a flip into the driver's own framebuffers completes at once.
Error and loading screens drawn with pax-gfx into a temporary buffer must
wait, then free. tanmatsu-lara: `main/main.cpp`, `draw_screen()` (e42255d).

## Log the frame split from the first build

**Every 5 s, log fps, picture size and three times: game, conversion,
waiting for the panel.** Take the time before the conversion, after it, and
after `display_present_async()` returns. "Game" is the rest of the frame.
Compile it out of release builds. tanmatsu-duke3d: `port/sdl12_video.c`,
`present()` and `SDL_UpdateRect()`; tanmatsu-descent: `port/sdl12_video.c`,
`SDL_Flip()`.

| Reading | Meaning | What to do |
|---|---|---|
| Waiting above 0, game small | present ceiling | nothing: Duke3D shipped at about 45 fps |
| Conversion 14 to 17 ms | CPU loop on a large frame | PPA L8 blend |
| Conversion small, waiting 0, game large | the renderer | lower the resolution, then profile the game |
| Game grows when work moves to core 1 | PSRAM bandwidth | move the work to DMA or the PPA, not to a CPU loop |
