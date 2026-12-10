---
name: tanmatsu
description: Building, updating, debugging or releasing an app, game or emulator for the Tanmatsu badge (ESP32-P4 with an ESP32-C6 radio, badge.team BSP; the Konsool is the same board). Use in any project that depends on badgeteam/badge-bsp, builds with DEVICE=tanmatsu, uses badgelink or make install/run, or is about to open a /dev/ttyACM of a connected badge; when moving an app to badge-bsp 2 or ESP-IDF 6; when writing metadata.json or a pull request for the badge app repository; or when touching the hardware - ES8156 audio, the 800x480 MIPI-DSI panel, pax-gfx, the keyboard, the SD card, AppFS.
---

# Tanmatsu app development

Badges built around an ESP32-P4 application processor with an ESP32-C6 radio
coprocessor alongside it. The two facts below cause more lost time than
everything else combined, so they come first.

## Flash over badgelink, debug over serial

**The rule: no esptool, no `make flash`, no `idf.py flash`, on any
`ttyACM` of a connected badge, whichever chip it belongs to.** It holds for
an `rfc2217://` port that forwards one, too. **Serial debugging over the
USB-C port is welcome**: read the console, run a monitor, send a line. The
human encourages it; only writing the chips over serial is forbidden.

A connected badge exposes up to **two** USB devices through an internal hub:

| USB id | What it is | How to reach it |
|---|---|---|
| `303a:1001` Espressif USB JTAG/serial | the **ESP32-C6 radio coprocessor**, or the **ESP32-P4's own console** in USB debug mode; both can be there at once | `/dev/ttyACM*` |
| `16d0:0f9a MCS Tanmatsu` | the **ESP32-P4 application processor**, while the launcher is in USB (BadgeLink) mode | badgelink, **no tty** |

All three tools target `/dev/ttyACM*`, and both chips get hurt:

- On the C6, opening the port with esptool resets the chip. The reset takes
  the radio and the running badge down.
- On the P4's console, `make flash` writes the app's bootloader and
  partition table over the badge's, and writes the app into ota_0 over the
  launcher. Badgelink goes away with the launcher
  (Nicolai-Electronics/tanmatsu-template `Makefile`, target `flash`;
  `partition_tables/esp32p4-16mb.csv`, `ota_0` at 0x20000).

`lsusb` is safe, and so is reading a console. Writing a chip is not.

Which chip a `ttyACM` belongs to cannot be read from its name or its USB id:
the two `303a:1001` devices have identical descriptors except the serial
number (nullislandspace/tanmatsu-badgenet `README.md:16-18`, a61329c).
From launcher v0.0.6 (ce03dec, 2025-07-13) the launcher switches USB to
debug mode before it starts an app. From v0.1.3 (bee651d, 2026-04-30) it
also powers the radio off (Nicolai-Electronics/tanmatsu-launcher
`main/menu/apps.c`, `prepare_device_for_app_launch()`, 3ceac92). So with
v0.1.3 or later, while an app runs, the one `303a:1001` is usually the P4's
console, and a second appears when the app turns the radio on. Before
v0.1.3 the radio stays on, so expect the C6's device beside it.
**Mind the USB-A port.** It is the host port for keyboards, pads and
drives, and an app that runs USB host on it changes what the USB-C side
shows: tanmatsu-c64 reports that the console goes away when its app turns
on host mode (badgeteam/tanmatsu-c64 `CLAUDE.md:131-134`, 5ef8625). The
BSP's mode switch swaps only the Full-Speed PHYs behind USB-C, and
`usb_host_install()` picks the High-Speed controller by default
(`references/conventions.md`), so where the loss comes from is not known.
When the console is gone in a USB-host app, log to the SD card instead
(`port-game`, `diagnostics.md`).

**When USB-C is a device, there is no console on it.** The P4's USB Serial
JTAG and its Full-Speed OTG controller share the PHY behind USB-C, and
`bsp_usb_device_mode_set(BSP_USB_MODE_DEVICE)` gives it to OTG
(badge-bsp 2.0.3 `targets/tanmatsu/badge_bsp_usb_device.c:13-42`). The
launcher's BadgeLink mode and every TinyUSB app do that, so their console
is gone; the app repository's "USB HID keyboard" and "USB disk drive" say
so in their READMEs (Nicolai-Electronics/tanmatsu-usb-keyboard 566bd53,
tanmatsu-usb-msc 4a5e349; ignore the `make flashmonitor` lines there).
Log over a UART then. The app repository's "USB CDC serial port"
(`nl.nicolaielectronics.usbserial`, Nicolai-Electronics/tanmatsu-usb-cdc-app
2c8a5f5) makes a second Tanmatsu a USB-to-UART adapter: CATT D5 is TX, D1
is RX, and the PC's baud rate and framing apply live.

Read the console with whatever you like: `idf.py -p <tty> monitor
--no-reset`, `picocom`, `cat`. `--no-reset` matters: a monitor that toggles
DTR and RTS resets the chip on the other end, the P4 back to the launcher
or the C6 with the radio. Know which tty is which first.
`scripts/p4port.sh` (in this skill's folder) tells them apart. Run it from
the app's project folder: `p4port.sh --learn` with the badge in BadgeLink
mode stores the P4's hub port, and the C6's serial number beside it, in
`./build`. Later, in debug mode, `p4port.sh` prints the P4's tty. It opens
nothing. `scripts/p4console.py --seconds 10 --out console.txt` reads the
P4's console in one step: it asks `p4port.sh` first, clears DTR and RTS
before the open, and sends text only (`--send BADGELINK`). Run it with badgelink's
`tools/.venv/bin/python`, which has pyserial. Both come from
annejan/tanmatsu-portals-grace (`tools/p4port.sh`; `Makefile:459-460`,
f2f14ff), whose checkout may be `~/Projects/tanmatsu-portal`.

badgenet (nullislandspace/tanmatsu-badgenet) forwards both consoles over
RFC2217, and its C6 unit holds the C6's tty open. That proxy opens the C6's
port, and it is there for remote esptool use, which this skill forbids on a
running badge. Do not install its C6 unit, and never point esptool,
`make flash` or `idf.py flash` at either console port it forwards. Reading
them is fine.

Upload a P4 app over badge link instead:

```
make install DEVICE=tanmatsu    # badgelink appfs upload
make run DEVICE=tanmatsu        # start it by slug
```

Badge link lives in the **launcher**, so it is only reachable while the
launcher is running. After `make run` starts an app the badge leaves USB mode
and the next upload fails with "Badge not found" until you return to the
launcher home screen and press the purple diamond.

Only one badgelink command can hold the badge at a time. A second one, from
another session, fails with `usb.core.USBError: [Errno 16] Resource busy`;
it works again once the first is done. Agree on who holds the badge before
an upload. With the `tanmatsu` MCP server (this repository's
`mcp/tanmatsu_mcp.py`), that is `badge_claim` and `badge_release` instead
of messages, and `appfs_install` checks the room before it uploads. The
SD card is guarded, since every app keeps its data, saves and logs there:
write only in your own folders. The internal FAT (`/int`) is a playground.

`16d0:0f9a` is the launcher's own USB device, so `lsusb | grep 16d0:0f9a` is a
safe test for "ready for badgelink". While an app runs, `lsusb` shows only
`303a:1001`. While the launcher itself runs in debug mode, it also listens
on the P4's console, as long as its log output is on; an app does not. A
line `BADGELINK` switches it back to BadgeLink mode without the purple
diamond (Nicolai-Electronics/tanmatsu-launcher `main/usb_device.c:206-260`,
3ceac92). Send it to the P4's console, not the C6's: identify the port
first, as above. Retry the first transfer after a switch: it can fail while the device
is still enumerating (annejan/tanmatsu-portals-grace
`tools/badgelink_retry.sh`).

AppFS is one 8192K partition shared by every installed app, with 8128K usable
in 64K pages. An upload deletes the app with the same slug before it looks for
room, so an upload that fails because AppFS is full leaves that slug with no
app. `badgelink.sh appfs usage` shows the room; `scripts/appfs-fit.sh
<app.bin> <slug>` says in 64K pages whether the app fits, before you upload.
To remove an app: `badgelink.sh appfs delete <slug>` (there is no `rm`).

**Before you upload, ask.** Other sessions may share the badge. Say who you
are, what you upload and for how long, which app you would delete for room,
and send "free" when done (`port-game` skill, `references/shared-badge.md`).

## The function keys are coloured shapes

There is no F7 to F12. The hardware has exactly `key_f1` through `key_f6`,
printed as a red cross, orange triangle, yellow square, green circle, blue
cloud and purple diamond. Binding anything above F6 produces a control the user
can never press. ESC exists and the launcher uses it for back.

The built-in keyboard also has no Page Up, Page Down, Home, End, Insert,
Delete or Caps Lock. `bsp/input.h` has scancodes for those keys and for F7 to
F12, but only a USB keyboard sends them.

## Getting oriented

Which file for which work:

| Work | Read |
|---|---|
| A new app | the template (below), then `references/conventions.md`; for display, audio, USB HID, SD log and crash record, the components of annejan/tanmatsu-port-kit |
| Moving an app to badge-bsp 2 or ESP-IDF 6 | "Updating an app to badge-bsp 2 and ESP-IDF 6", below |
| Porting a PC game | the `port-game` skill |
| An emulator, or more engines or games in an existing port | `port-game`: `SKILL.md`, "Which references for which work" |
| A release or an app repository pull request | "Publishing an app", below; `port-game` `references/release.md`, its checklist at the end |
| Sharing the badge with other sessions | `port-game` `references/shared-badge.md` |
| A crash, stall, no sound or a slow SD card | `port-game` `references/symptoms.md` |

- `references/conventions.md` is the detailed reference: flashing and badgelink
  argument order, the app repository metadata schema, audio, display, input,
  and the pitfalls that are already written down in other projects. Every entry
  cites the file and line it came from. Read the relevant section before
  designing something from scratch.
- To port an existing game, use the `port-game` skill and start from a
  sibling game port, not from the template. This skill covers the platform;
  that one covers the port.
- For a new app, start from `Nicolai-Electronics/tanmatsu-template`, which
  already has the Makefile, `sdkconfigs/`, and partition tables wired up, and
  pins badge-bsp 2.x.
- There are many working apps to copy from. Reading one is almost always
  faster and more correct than inferring the pattern. The `port-game`
  skill's `references/other-ports.md` lists other people's games and
  emulators on the badge and on other ESP32-P4 boards, with what each one
  teaches.
- Apps that run as files on `/int` or the card through GraceLoader
  (`"type": "script"`, `"interpreter": "at.cavac.graceloader"`) follow
  other rules:
  see `references/conventions.md`, section GraceLoader apps.

**Write down what you learn.** Keep a `## Lessons for the skill` section
in the project's `NOTES.md`: one bullet per lesson with the fact, its
source, "Badge: yes" if seen on the badge, and the skill file it belongs in
(`port-game` SKILL.md, "Before you start", has the format). The skills
repository collects these sections.

## Where the code is

A repository named as `<owner>/<name>` in this skill is
`github.com/<owner>/<name>`. The ones every app meets:

| What | Repository |
|---|---|
| BSP (`badgeteam/badge-bsp` in the component registry) | https://github.com/badgeteam/esp32-component-badge-bsp |
| badgelink (the clone in every app's `badgelink/`) | https://github.com/badgeteam/esp32-component-badgelink |
| AppFS | https://github.com/badgeteam/esp32-component-appfs |
| USB HID host (`badgeteam/hid-host`) | https://github.com/badgeteam/esp32-component-hid-host |
| USB keyboards, mice and pads on USB-A (`badgeteam/usb-input`, from the TIC-80 port) | https://github.com/badgeteam/esp32-component-usb-input |
| Bluetooth LE HID host (not in the registry yet: a git dependency) | https://github.com/badgeteam/esp32-component-ble-hid-host |
| Launcher | https://github.com/Nicolai-Electronics/tanmatsu-launcher |
| App template | https://github.com/Nicolai-Electronics/tanmatsu-template |
| App repository (`metadata.json`, the validator) | https://github.com/Nicolai-Electronics/app-repository |
| pax-gfx (`robotman2412/pax-gfx`) | https://github.com/robotman2412/pax-graphics |
| GraceLoader | https://github.com/nullislandspace/tanmatsu-graceloader |

The other badge.team components are under https://github.com/badgeteam.

`references/conventions.md` cites some projects by the name of their
checkout, without the owner:

| Cited as | Repository |
|---|---|
| `tanmatsu-launcher`, `tanmatsu-template`, `app-repository` | in the table above |
| `tanmatsu-lara` and the other game ports | https://github.com/annejan, listed with their URLs in the `port-game` skill |
| `tanmatsu-scummvm` | https://github.com/annejan/tanmatsu-scummvm |
| `tanmatsu-strudel` | https://github.com/annejan/tanmatsu-live (the checkout has the older name) |
| `tanmatsu-markdown-viewer` | https://github.com/Nicolai-Electronics/tanmatsu-markdown-viewer |
| `tanmatsu-tadoom` | https://github.com/nullislandspace/tanmatsu-tadoom |
| `tanmatsu-c64` | https://github.com/badgeteam/tanmatsu-c64 (a fork of ranzbak/c64-konsool, which holds the older history) |

## Things worth knowing before you design

**Display.** The panel is portrait and the BSP asks for a 270 degree rotation.
`bsp_display_get_parameters` returns **panel** dimensions (480x800) while the
pax buffer you draw into is 800x480 after the orientation is applied. Lay out
against `pax_buf_get_width()`/`pax_buf_get_height()`, and pass the panel
dimensions only to `bsp_display_blit`. Mixing these up puts the right third of
the screen off the edge.

Draw into the panel's own framebuffers, not into a copy: with `.display.num_fbs = 2`
in the `bsp_configuration_t`, get them with
`esp_lcd_dpi_panel_get_frame_buffer(bsp_display_get_panel(), 2, &fb0, &fb1)`;
a blit of one of them makes the DPI driver switch to it without copying
(`port-game` `references/display.md`). Not with
`bsp_display_get_framebuffer_n()`: in badge-bsp 2.0.3 it passes its index
as the number of buffers (`targets/tanmatsu/badge_bsp_display.c:327-328`),
so index 0 fails and `bsp_display_get_framebuffer()` with it (konsoolnes
12f5367).

`bsp_display_blit(x_start, y_start, x_end, y_end, buffer)` takes **end
coordinates**, not included. The header of badge-bsp 1.4.0 and older names the
last two `width` and `height`; 1.5.0 and later name them correctly. They
coincide for a full screen blit from 0,0, which is why it is easy to miss.

From badge-bsp 2.0.1 the blit returns before the transfer has completed, and
the buffer must stay valid until then. Call `bsp_display_wait(UINT32_MAX)`
after the blit, before you free or reuse the buffer.

**Audio.** `bsp_device_initialize` already calls `bsp_audio_initialize`, so just
take the I2S handle with `bsp_audio_get_i2s_handle` and set your rate. 16 bit
signed stereo frames. The BSP sets the slot format (MSB in badge-bsp 2.x,
Philips in 1.1.0 and 1.4.0) and that does not change what you write. Enable the
amplifier through `bsp_audio_set_amplifier`. `bsp_audio_set_volume` takes 0 to
100; badge-bsp 2.x starts at 50. Put the render loop in IRAM, so a flash-cache
miss cannot stall it (ESP-IDF `docs/en/api-guides/performance/speed.rst`). Put
hot buffers in internal RAM: the framebuffers, the panel's DMA refresh and
both cores all use PSRAM, so a big blit and an audio task fight over it (not
measured on the badge). Flash is on a bus of its own on the P4 (ESP-IDF
`components/esp_psram/esp32p4/Kconfig.spiram`, help of
`SPIRAM_XIP_FROM_PSRAM`). The speaker plays little below about 300 Hz
(annejan/tanmatsu-portals-grace 88385bf).

pax-gfx also builds on a PC, so a screen can be checked before it goes to
the badge: `cmake -S managed_components/robotman2412__pax-gfx -B build
-DPAX_STATIC=ON`, then `cmake --build build`, gives `libpax_gfx.a` and
`libpax_gui.a`. Keep the drawing in a file without BSP calls, and let a host
program draw into the same pax buffer and write it as an image
(annejan/konsool-HID `main/screen.c`, `tools/screenshot/`, 4ab163b).

**Keyboard.** `.ascii` in a keyboard event is chosen from the base and shift
layers only. Characters reached through AltGr appear correctly in `.utf8` while
`.ascii` still holds the unshifted character, so trust `.utf8` when it is a
single byte.

**Storage.** A clean badge has only the internal `locfd` FAT partition, mounted
at `/int`; a microSD card is common but not guaranteed and goes at `/sd`. From
badge-bsp 1.6.1 the BSP owns the card: mount it with
`bsp_storage_mount(BSP_STORAGE_TYPE_SDCARD, "/sd")`, because a hand-made mount
that claims the card's power regulator fails. That call allows 10 open files
and does not format; `bsp_storage_mount_advanced` takes both as arguments.
Never mount either with `format_if_mount_failed = true`: `locfd` also holds
the launcher's record of every installed app.

## Updating an app to badge-bsp 2 and ESP-IDF 6

From ranzbak/konsoolnes ca6d3cd (badge-bsp 2.0.3, ESP-IDF 6.0.2) and the
ports in the `port-game` skill:

1. `main/idf_component.yml`: `badgeteam/badge-bsp: "=2.0.3"`,
   `robotman2412/pax-gfx: "=2.2.2"`; take pax-codecs from the registry
   (`=1.0.1`, as the launcher does) instead of a copy.
2. Renames: `lcd_color_rgb_pixel_format_t` and `LCD_COLOR_FMT_RGB565`
   become `bsp_display_color_format_t` and
   `BSP_DISPLAY_COLOR_FORMAT_16_565RGB`; `lcd_rgb_data_endian_t` becomes
   `bsp_display_endianness_t`; `bsp_display_get_parameters()` takes a
   fourth argument (the endianness, or `NULL`).
3. `bsp_device_initialize(&config)` takes a `bsp_configuration_t`
   (`.display.requested_color_format`, `.display.num_fbs`;
   `bsp/display.h:60-61`). It now sets up the LEDs,
   the codec and I2S channel, and the GPIO interrupt service: remove the
   app's own `bsp_led_initialize()`, `bsp_audio_initialize()` and
   `gpio_install_isr_service()`.
4. The BSP owns the SD card's power: mount with `bsp_storage_mount()`
   (Storage, below).
5. The framebuffers: not through `bsp_display_get_framebuffer_n()` (Display,
   below). A blit returns early: `bsp_display_wait()` before reusing the
   buffer.
6. `sdkconfigs/tanmatsu`: `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y`,
   `CONFIG_ESP32P4_REV_MIN_1=y`, `CONFIG_ESP32P4_REV_MIN_FULL=1`,
   `CONFIG_ESP_REV_MIN_FULL=1`. ESP-IDF 6 otherwise builds for a chip
   revision the badge does not have, and the bootloader drops the image:
   a reset loop with a dark screen. Also `CONFIG_COMPILER_OPTIMIZATION_PERF=y`
   (with `-Og` the NES emulator fell below 50 fps, and its music played slow
   and low) and `CONFIG_CACHE_L2_CACHE_256KB=y` (konsoolnes
   `sdkconfigs/tanmatsu:38-48`).
7. GCC 15 defaults to C23, which rejects old code's own `bool`, `true` and
   `false` and K&R definitions: `-std=gnu17` for that component
   (`target_compile_options(${COMPONENT_LIB} PRIVATE
   $<$<COMPILE_LANGUAGE:C>:-std=gnu17>)`). pax-codecs' zlib fails
   `-Werror=old-style-definition`: copy the launcher's
   `foreach(zlib_target zlib zlibstatic)` block with
   `-Wno-error=old-style-definition` and `-Wno-error=implicit-fallthrough`,
   after `project()` (tanmatsu-launcher `CMakeLists.txt:6-14`).
8. `metadata.json`: `"bsp_version": 2`, targets `["tanmatsu"]`, a new
   `revision`; `scripts/check-metadata.sh` (Publishing, below).

## Publishing an app

Apps are listed by a `metadata.json` validated on every PR to the app
repository. `name` and `description` must match
`^[A-Za-z0-9_\- .!@#$%^&*()/\\]+$`, which rejects commas, colons and
apostrophes, and `description` is at most 256 characters. Target
`["tanmatsu"]`. The full schema and its limits are in
`references/conventions.md`.

`scripts/check-metadata.sh <metadata.json>` checks the pattern, the lengths,
the targets and `bsp_version` with plain messages, then runs the
repository's own validator from `~/Projects/app-repository/.validator` (or
the checkout you name). A git worktree of the app repository has no
`.validator/node_modules`: give the main checkout. Run it before the tag.

**Tanmatsu only.** The app repository removed `konsool` from every entry
(Nicolai-Electronics/app-repository 618f43b, 2026-12-08), and badge.team
will not make a Konsool until the ESP32-P4X is stable (the human,
2026-12-09). A new app needs no `konsool` target, no `sdkconfigs/konsool`,
no `DEVICE=konsool` build and no Konsool CI job.

**Upstream edits merged entries.** 618f43b changed the metadata of 66 apps
under their authors. Before an update pull request, fetch upstream and
start from its current `<slug>/metadata.json`, not from your own copy.

Build new apps on badge-bsp 2.x and put `"bsp_version": 2` in each
`application[]` entry: only BSP 2 knows the updated Tanmatsu display.
`repository_url` is an optional top-level key for the source repository.
