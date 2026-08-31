---
name: tanmatsu
description: Building apps for the Tanmatsu and Konsool badges (ESP32-P4, badge.team BSP). Use when working in a project that depends on badgeteam/badge-bsp, targets DEVICE=tanmatsu or konsool, uses badgelink, or touches ESP32-P4 badge hardware - audio over the ES8156 codec, the 800x480 MIPI-DSI panel with pax-gfx, the TCA8418 keyboard, AppFS packaging, or the app repository metadata schema.
---

# Tanmatsu and Konsool app development

Badges built around an ESP32-P4 application processor with an ESP32-C6 radio
coprocessor alongside it. The two facts below cause more lost time than
everything else combined, so they come first.

## Never point esptool at the serial port

A connected badge exposes **two** USB devices through an internal hub:

| USB id | What it is | How to reach it |
|---|---|---|
| `303a:1001` Espressif USB JTAG/serial | the **ESP32-C6 radio coprocessor** | `/dev/ttyACM*` |
| `16d0:0f9a MCS Tanmatsu` | the **ESP32-P4 application processor** | badgelink, **no tty** |

`make flash`, `idf.py flash` and `esptool` all target `/dev/ttyACM*`, which is
the C6. Connecting to it resets the radio coprocessor and takes the running
badge down. `lsusb` is safe; opening the port is not.

Upload a P4 app over badge link instead:

```
make install DEVICE=tanmatsu    # badgelink appfs upload
make run DEVICE=tanmatsu        # start it by slug
```

Badge link lives in the **launcher**, so it is only reachable while the
launcher is running. After `make run` starts an app the badge leaves USB mode
and the next upload fails with "Badge not found" until you return to the
launcher home screen and press the purple diamond.

## The function keys are coloured shapes

There is no F7 to F12. The hardware has exactly `key_f1` through `key_f6`,
printed as a red cross, orange triangle, yellow square, green circle, blue
cloud and purple diamond. Binding anything above F6 produces a control the user
can never press. ESC exists and the launcher uses it for back.

## Getting oriented

- `references/conventions.md` is the detailed reference: flashing and badgelink
  argument order, the app repository metadata schema, audio, display, input,
  and the pitfalls that are already written down in other projects. Every entry
  cites the file and line it came from. Read the relevant section before
  designing something from scratch.
- Start from `badgeteam/tanmatsu-template`, which already has the Makefile,
  `sdkconfigs/`, and partition tables wired up.
- There are many working apps to copy from. Reading one is almost always
  faster and more correct than inferring the pattern.

## Things worth knowing before you design

**Display.** The panel is portrait and the BSP asks for a 270 degree rotation.
`bsp_display_get_parameters` returns **panel** dimensions (480x800) while the
pax buffer you draw into is 800x480 after the orientation is applied. Lay out
against `pax_buf_get_width()`/`pax_buf_get_height()`, and pass the panel
dimensions only to `bsp_display_blit`. Mixing these up puts the right third of
the screen off the edge.

`bsp_display_blit(x_start, y_start, x_end, y_end, buffer)` takes **end
coordinates**, despite the header naming the last two `width` and `height`.
They coincide for a full screen blit from 0,0, which is why it is easy to miss.

**Audio.** `bsp_device_initialize` already calls `bsp_audio_initialize`, so just
take the I2S handle with `bsp_audio_get_i2s_handle` and set your rate. 16 bit
stereo, Philips format. Enable the amplifier through
`bsp_audio_set_amplifier`. Put the render loop in IRAM and hot buffers in
internal RAM: instruction fetch and PSRAM share one MSPI bus, so a big
framebuffer blit and an audio task fight over it.

**Keyboard.** `.ascii` in a keyboard event is chosen from the base and shift
layers only. Characters reached through AltGr appear correctly in `.utf8` while
`.ascii` still holds the unshifted character, so trust `.utf8` when it is a
single byte.

**Storage.** A clean badge has only the internal `locfd` FAT partition, mounted
at `/int`; a microSD card is common but not guaranteed. Never mount either with
`format_if_mount_failed = true`: `locfd` also holds the launcher's record of
every installed app.

## Publishing an app

Apps are listed by a `metadata.json` validated on every PR to the app
repository. `name` and `description` must match
`^[A-Za-z0-9_\- .!@#$%^&*()/\\]+$`, which rejects commas, colons and
apostrophes. Target `["tanmatsu", "konsool"]` together unless there is a reason
not to; they are the same board. The full schema and its limits are in
`references/conventions.md`.
