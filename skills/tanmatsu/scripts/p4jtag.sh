#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
#
# JTAG on the Tanmatsu's ESP32-P4 over USB-C, with no extra hardware: the
# P4's USB Serial/JTAG unit (303a:1001) carries JTAG next to the console.
#
#   p4jtag.sh              start OpenOCD on the P4's unit; GDB on :3333
#   p4jtag.sh --serial     only print the P4's USB serial
#   p4jtag.sh -c <command> ...   more OpenOCD arguments, for a scripted run
#                          that ends in -c shutdown (the tanmatsu MCP
#                          server's badge_recover does this)
#
# Run it from the app's project folder, with the app running (debug mode),
# after `p4port.sh --learn` once in BadgeLink mode. The C6 shows the same
# USB id, so the unit is chosen by its serial (`adapter serial`), found
# through p4port.sh; never by "the first one". OpenOCD is started without a
# reset: the app keeps running until GDB interrupts it.
#
# Then, in another shell:
#   riscv32-esp-elf-gdb -ex 'target extended-remote :3333' build/tanmatsu/application.elf
# Ctrl-C halts both cores; `bt`, `info threads` (FreeRTOS tasks), `c`.
# Never `load` and never `monitor program_esp` / `flash write_image`: those
# write the P4's flash over the launcher. `monitor reset` restarts the
# badge into the launcher.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
tty="$("$here/p4port.sh")" || exit 1
dev="$(readlink -f "/sys/class/tty/$(basename "$(readlink -f "$tty")")/device")"
serial="$(cat "$(dirname "$dev")/serial" 2>/dev/null || true)"
if [[ -z "$serial" ]]; then
    echo "p4jtag: no USB serial for $tty" >&2
    exit 1
fi
if [[ "${1:-}" == "--serial" ]]; then
    echo "$serial"
    exit 0
fi
openocd="$(command -v openocd 2>/dev/null || ls -d "$HOME"/.espressif/tools/openocd-esp32/*/openocd-esp32/bin/openocd 2>/dev/null | sort | tail -1)"
if [[ -z "$openocd" || ! -x "$openocd" ]]; then
    echo "p4jtag: no openocd-esp32 (ESP-IDF's tools: idf_tools.py install openocd-esp32)" >&2
    exit 1
fi
scripts="$(dirname "$(dirname "$openocd")")/share/openocd/scripts"
echo "p4jtag: P4 console $tty, USB serial $serial; GDB on :3333, telnet on :4444" >&2
exec "$openocd" -s "$scripts" -f board/esp32p4-builtin.cfg -c "adapter serial $serial" "$@"
