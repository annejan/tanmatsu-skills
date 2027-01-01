#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2027 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
#
# Does the app that runs on the badge still show new pictures? For apps with
# tanmatsu-port-kit, release builds too: no console is needed.
#
#   p4-draws.sh <ELF of the running build> [seconds between the looks, 4]
#
# Reads the count of shown pictures of tpk_display (and the volume of
# tpk_audio) twice over JTAG. Each look halts the chip for some milliseconds;
# nothing is written. The ELF must be of the running build, or of one with the
# same source and the same ESP-IDF. Look when the game is past its loading.
# Exit code: 0 it draws, 1 it stands still, 2 no counter in the ELF, 3 no look.

set -u
elf=${1:?usage: p4-draws.sh <ELF> [seconds]}
pause=${2:-4}
here=$(cd "$(dirname "$0")" && pwd)
readelf=$(ls "$HOME"/.espressif/tools/riscv32-esp-elf/*/riscv32-esp-elf/bin/riscv32-esp-elf-readelf 2>/dev/null | tail -1)
[ -n "$readelf" ] || readelf=$(command -v riscv32-esp-elf-readelf || command -v readelf)

# The address of a static variable, by the name of its source file
address() {
    "$readelf" -sW "$elf" | awk -v F="$1" -v S="$2" '$4 == "FILE" {f = $8} f == F && $8 == S {print $2; exit}'
}
count=$(address tpk_display.c stats)
volume=$(address tpk_audio.c volume)
[ -n "$count" ] || { echo "no counter of tpk_display in $elf"; exit 2; }

look() {
    timeout 25 "$here/p4jtag.sh" -c init -c halt -c "targets esp32p4.hp.cpu0" \
        -c "echo \"LOOK [read_memory 0x$count 32 1] [read_memory 0x${volume:-$count} 32 1]\"" \
        -c resume -c "targets esp32p4.hp.cpu1" -c "catch {resume}" -c shutdown 2>&1 |
        sed -n 's/.*LOOK \(0x[0-9a-f]*\) \(0x[0-9a-f]*\).*/\1 \2/p' | tail -1
}
read -r first level <<< "$(look)"
begin=$(date +%s%N)
sleep "$pause"
read -r second level <<< "$(look)"
end=$(date +%s%N)
[ -n "$first" ] && [ -n "$second" ] || { echo "could not look: does the app run, is the USB-C cable in?"; exit 3; }

shown=$((second - first))
[ -z "$volume" ] || echo "volume $((level))"
echo "pictures: $((first)), then $((second)): $((shown * 10000 / ((end - begin) / 100000))) a second"
if [ "$shown" -gt 0 ]; then echo "it draws"; else echo "it stands still"; exit 1; fi
