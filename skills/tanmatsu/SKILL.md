---
name: tanmatsu
description: Building apps for the Tanmatsu and Konsool badges (ESP32-P4, badge.team BSP). Use when working in a project that depends on badgeteam/badge-bsp, targets DEVICE=tanmatsu or konsool, uses badgelink, or touches ESP32-P4 badge hardware - audio over the ES8156 codec, the 800x480 MIPI-DSI panel with pax-gfx, the built-in keyboard, AppFS packaging, or the app repository metadata schema.
---

# Tanmatsu and Konsool app development

Badges built around an ESP32-P4 application processor with an ESP32-C6 radio
coprocessor alongside it. The two facts below cause more lost time than
everything else combined, so they come first.

## Never point esptool at the serial port

**The rule: no esptool, no `make flash`, no `idf.py flash`, on any
`ttyACM` of a connected badge, whichever chip it belongs to.** It holds for
an `rfc2217://` port that forwards one, too.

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

`lsusb` is safe. Opening the port is not.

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
tanmatsu-c64 reports that the console goes away when its app turns the USB
port into a host for a gamepad or a drive (badgeteam/tanmatsu-c64
`CLAUDE.md:131-134`, 5ef8625).

Reading the P4's console is the one exception to "do not open the port".
Open it only after `tools/p4port.sh` has identified it: the script learns
the P4's hub port in BadgeLink mode, and the C6's serial number beside it
(annejan/tanmatsu-portals-grace `tools/p4port.sh`). The script only finds
the device. It opens nothing. Never open a tty you have not identified, and
never guess. Clear DTR and RTS as soon as the port is open, as
`make mode_badgelink` does (annejan/tanmatsu-portals-grace
`Makefile:459-460`, f2f14ff). Read and send text only: the rule above still
holds.

badgenet (nullislandspace/tanmatsu-badgenet) forwards both consoles over
RFC2217, and its C6 unit holds the C6's tty open. That proxy opens the C6's
port, and it is there for remote esptool use, which this skill forbids on a
running badge. Do not install its C6 unit, and never point esptool,
`make flash` or `idf.py flash` at either console port it forwards.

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
an upload.

`16d0:0f9a` is the launcher's own USB device, so `lsusb | grep 16d0:0f9a` is a
safe test for "ready for badgelink". While an app runs, `lsusb` shows only
`303a:1001`. While the launcher itself runs in debug mode, it also listens
on the P4's console, as long as its log output is on; an app does not. A
line `BADGELINK` switches it back to BadgeLink mode without the purple
diamond (Nicolai-Electronics/tanmatsu-launcher `main/usb_device.c:206-260`,
3ceac92). Sending it opens the P4's console, so identify the port first, as
above. Retry the first transfer after a switch: it can fail while the device
is still enumerating (annejan/tanmatsu-portals-grace
`tools/badgelink_retry.sh`).

AppFS is one 8192K partition shared by every installed app, with 8128K usable
in 64K pages. An upload deletes the app with the same slug before it looks for
room, so an upload that fails because AppFS is full leaves that slug with no
app. `badgelink.sh appfs usage` shows the room.

## The function keys are coloured shapes

There is no F7 to F12. The hardware has exactly `key_f1` through `key_f6`,
printed as a red cross, orange triangle, yellow square, green circle, blue
cloud and purple diamond. Binding anything above F6 produces a control the user
can never press. ESC exists and the launcher uses it for back.

The built-in keyboard also has no Page Up, Page Down, Home, End, Insert,
Delete or Caps Lock. `bsp/input.h` has scancodes for those keys and for F7 to
F12, but only a USB keyboard sends them.

## Getting oriented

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

## Where the code is

A repository named as `<owner>/<name>` in this skill is
`github.com/<owner>/<name>`. The ones every app meets:

| What | Repository |
|---|---|
| BSP (`badgeteam/badge-bsp` in the component registry) | https://github.com/badgeteam/esp32-component-badge-bsp |
| badgelink (the clone in every app's `badgelink/`) | https://github.com/badgeteam/esp32-component-badgelink |
| AppFS | https://github.com/badgeteam/esp32-component-appfs |
| USB HID host (`badgeteam/hid-host`) | https://github.com/badgeteam/esp32-component-hid-host |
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

## Publishing an app

Apps are listed by a `metadata.json` validated on every PR to the app
repository. `name` and `description` must match
`^[A-Za-z0-9_\- .!@#$%^&*()/\\]+$`, which rejects commas, colons and
apostrophes. Target `["tanmatsu"]`. The full schema and its limits are in
`references/conventions.md`.

**Konsool support can be dropped.** badge.team will not make a Konsool until
the ESP32-P4X is stable (the human, 2026-12-09). A new app needs no
`konsool` target, no `sdkconfigs/konsool`, no `DEVICE=konsool` build and no
Konsool CI job. Apps that already list `konsool` can keep it; nobody can
test it.

Build new apps on badge-bsp 2.x and put `"bsp_version": 2` in each
`application[]` entry: only BSP 2 knows the updated Tanmatsu display.
`repository_url` is an optional top-level key for the source repository.
