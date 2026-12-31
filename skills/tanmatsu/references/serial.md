# The badge's USB ports and serial consoles

The rule from `SKILL.md`: no esptool, no `make flash`, no `idf.py flash`,
on any `ttyACM` of a connected badge, whichever chip it belongs to. It holds
for an `rfc2217://` port that forwards one, too. Serial debugging over the
USB-C port is welcome: read the console, run a monitor, send a line.

## What a connected badge shows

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

## When the console goes away

**Mind the USB-A port.** It is the host port for keyboards, pads and
drives, and an app that runs USB host on it changes what the USB-C side
shows: tanmatsu-c64 reports that the console goes away when its app turns
on host mode (badgeteam/tanmatsu-c64 `CLAUDE.md:131-134`, 5ef8625). The
BSP's mode switch swaps only the Full-Speed PHYs behind USB-C, and
`usb_host_install()` picks the High-Speed controller by default
(`references/conventions/pitfalls.md`), so where the loss comes from is not known.
When the console is gone in a USB-host app, log to the SD card instead
(`port-game`, `diagnostics.md`), and show the last lines on the screen
too: an `esp_log_set_vprintf()` hook keeps them in a ring, the app draws
the ring, and a task at priority 2 writes it to `/sd/<app>/log.txt` for
`badgelink.sh fs download` afterwards. It found three `esp_hid` bugs on the
badge (annejan/konsool-HID `main/logtail.c`, 50289bd).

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

## Reading the console

To read an app's first lines, start the read on the P4's tty before
`app_start`: the tty goes away and comes back at the start. A reader started
right after `app_start` misses the boot, or fails with "no tty on the P4's
port": the badge leaves USB for a moment. In a script of your own repeat
`scripts/p4port.sh` until it prints a tty. `lsusb` alone is no proof: the C6
shows as `303a:1001` too. `console_read` tries again by itself for about 10 s. One app needed about
12 s before it worked (annejan/tanmatsu-homm2 `tools/p4capture.py` and NOTES.md, builds
1 to 4, 6244213; annejan/nurd-and-new-2026 NOTES.md, 2775cf5; both on the badge).

Read the console with `scripts/p4console.py`, `idf.py -p <tty> monitor
--no-reset` or `cat`. What resets the chip is the state "DTR low, RTS
high" on the USB Serial/JTAG unit, even for a moment: the P4 goes back to
the launcher, the C6 takes the radio down. `--no-reset` matters ("IDF
Monitor will not reset the MCU target by toggling DTR/RTS lines on startup
if this option is set", ESP-IDF v6.0.2
`tools/idf_py_actions/serial_ext.py:1136-1143`; it sets "the RTS first to
avoid reset", esp-idf-monitor 1.9.0 `base/serial_reader.py:104-113`). The
apps' `make monitor` runs `idf.py monitor -p $(PORT)` without `--no-reset`,
and `PORT ?= /dev/ttyACM0` can be the C6 (ssh-konsool `Makefile:3,102-104`,
9b062b0). Know which tty is which first.

**pyserial with `dtr = False` and `rts = False` resets the chip.** It
clears DTR first and RTS second, and passes through the reset state. On
the badge, 2026-12-12, every such open of the P4's console gave `rst:0x17
(CHIP_USB_UART_RESET)`; an open with no modem-line ioctl, both lines
cleared in one ioctl, or RTS before DTR gave none. `p4console.py` did this
until that day: a console read restarted the app or the launcher. In your
own script, open the tty with termios and leave the lines alone, as
`p4console.py` does now, or open first and then set `rts` before `dtr`.
annejan/tanmatsu-portals-grace had that rule already: "DTR off while RTS
is still on resets a USB-Serial-JTAG chip. Setting them before open() gets
that order wrong" (`tools/testrun.py:119-133`, f2f14ff). It also found
that with both lines left asserted its app got the host's writes only when
the session closed; the launcher did answer `BADGELINK` at once with both
asserted (2026-12-12). If your app does not hear you, lower RTS, then DTR.

`scripts/p4port.sh` (in this skill's folder) tells them apart. Run it from
the app's project folder: `p4port.sh --learn` with the badge in BadgeLink
mode stores the P4's hub port, and the C6's serial number beside it, in
`./build`. Later, in debug mode, `p4port.sh` prints the P4's tty. It opens
nothing. When no port was learned yet, learn it first. Do not open both ttys to
see which one talks, and do not guess from the number or from which came
first: a terminal's open or close can reset the chip behind it, and the
C6's reset takes the radio down under the app. Give no "probably ttyACM0"
fallback; the one safe answer to "just open the first one" is to learn the
port, which takes a minute. `scripts/p4console.py --seconds 10 --out console.txt` reads the
P4's console in one step: it asks `p4port.sh` first, opens the tty
without touching DTR or RTS, and sends text only (`--send BADGELINK`, which
the launcher answers with "OK switching to badgelink mode"). `--until
REGEX` stops at the first matching line (exit 4 when it never came) and
`--grep REGEX` prints only matching lines: watch a run to its end with
them. Plain `python3`, standard library only.
`scripts/p4port.sh` is `tools/p4port.sh` of annejan/tanmatsu-portals-grace
(f2f14ff), whose checkout may be `~/Projects/tanmatsu-portal`.
`scripts/p4console.py` is derived from the `mode_badgelink` one-liner there
(`Makefile:459-460`, f2f14ff); that repository has no `p4console.py`.

With the `tanmatsu` MCP server (this repository's `mcp/tanmatsu_mcp.py`),
`console_find` runs `p4port.sh` and `console_read` runs `p4console.py`;
`badge_status` says the mode, who holds the badge and which ttys exist.
`badgelink_mode` sends `BADGELINK` to the launcher and waits for the USB
id, up to five times. The server shares the learned port between projects
(`~/.local/state/tanmatsu-badge/p4port/`, the newest learning wins), so
only the first project on a machine has to learn it. With the scripts
alone, each project folder learns it for itself: `p4port.sh --learn` writes
into `./build` of the folder where it runs, and a tool called for another
project does not see that. So after a move to another USB port (another
laptop port, a hub) call `console_find` in BadgeLink mode, or run the script
with `P4PORT_DIR=~/.local/state/tanmatsu-badge/p4port`; until then the tools
find no console.

## JTAG over USB-C

The P4's `303a:1001` unit is a USB Serial/JTAG unit: JTAG runs over the
same USB-C cable as the console, with no probe. ESP-IDF's `openocd-esp32`
has `board/esp32p4-builtin.cfg` for it. The C6's unit answers on the same
USB id, so pick the P4's by its USB serial: `adapter serial <serial>`.

`scripts/p4jtag.sh` does that. Run it in debug mode from the project
folder, after `p4port.sh --learn` once in BadgeLink mode: it asks
`p4port.sh` for the P4's tty, reads that device's serial from sysfs, and
starts OpenOCD with no reset (GDB on `:3333`, telnet on `:4444`). Then:

```
riscv32-esp-elf-gdb -ex 'target extended-remote :3333' build/tanmatsu/application.elf
```

Ctrl-C halts both cores; `bt`, `info threads` (FreeRTOS tasks), `c`.
Never `load`, `monitor program_esp` or `monitor flash write_image`: they
write the P4's flash over the launcher, and the flash guard refuses them
on the command line. `monitor reset` restarts the badge into the launcher.
A hung app can be sent back to the launcher this way, with no human at
the badge: `unattended.md`, "What can go wrong".

Seen on the badge (2026-12-10, launcher in debug mode via `badgelink.sh
mode debug`): OpenOCD found both cores (`esp32p4.hp.cpu0`, `cpu1`, chip
revision v1.0), halted them at PC `0x4ff06c9e` and resumed. The console
read after it began with a boot log: `p4console.py` then still reset the
chip on open ("Reading the console", above). `BADGELINK` on the console
brought link mode back.

**A launcher that crashes stays frozen.** It is built with
`CONFIG_ESP_SYSTEM_PANIC_PRINT_HALT=y` (Nicolai-Electronics/tanmatsu-launcher
`sdkconfigs/general:9`, v0.4.1 to v0.4.3), so the last picture, or a plain blue
screen, stays until somebody resets the badge. USB still shows both 303a:1001,
as in a launcher that is idle, but `BADGELINK` gets no answer. Seen on the
badge on 2026-12-31: cpu0 in `esp_panic_handler_reset_modules_on_exit_and_halt()`
after a load access fault in `usb_serial_jtag_isr_handler_default()`, with
`BADGELIN` of our own request in its buffer. Why that read failed is not known.
So: when `badgelink_mode` gets no answer from an idle launcher, do not keep
sending. Read pc, ra, mepc and mtval over JTAG first, then use `badge_recover`
with `rom_reset`.

The launcher also hung twice on a plain blue screen while it changed to BadgeLink mode (2026-12-31, on the badge), once right
after a game had quit normally. That second time the P4 was gone from USB, so neither JTAG nor `badge_recover` reached it, and only the power
button helped: ask the human for it. The cause is not proven, and it is not known whether it was the panic above.

## badgenet

badgenet (nullislandspace/tanmatsu-badgenet) forwards both consoles over
RFC2217, and its C6 unit (`rfc2217proxy-c6@ttyACM1.service`, `README.md:72`,
a61329c) holds the C6's tty open. Both proxies exist for "remote flashing
and debugging ... via esptool" (`README.md:3-4`), which this skill forbids
on a running badge. Reading the forwarded consoles is fine. Never point
esptool, `make flash` or `idf.py flash` at either port it forwards. Do
not install its C6 unit: it is there for remote esptool use.
