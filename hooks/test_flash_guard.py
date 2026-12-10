#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Tests for flash-guard.py: python3 hooks/test_flash_guard.py

Each case is (expected exit code, command). 2 means blocked. The commands
run inside a fake Tanmatsu project, so the guard is active.
"""
import json
import os
import subprocess
import sys
import tempfile

GUARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flash-guard.py")

BLOCKED = [
    "python3 - <<'EOF'\nimport esptool\nesptool.main(['chip_id'])\nEOF",
    "cat <<EOF && esptool.py chip_id\nx\nEOF",
    "cat <<EOF; idf.py flash\nx\nEOF",
    "echo '<<X'\nesptool.py chip_id\nX",
    "# <<X\nesptool.py chip_id\nX",
    "timeout 60 esptool.py chip_id",
    "nice -n 5 esptool.py chip_id",
    "stdbuf -oL esptool.py chip_id",
    "sudo -E esptool.py chip_id",
    "sudo -u me esptool.py chip_id",
    "env -i PATH=/bin esptool.py chip_id",
    "/usr/bin/env esptool.py chip_id",
    "echo x | xargs esptool.py",
    "eval esptool.py chip_id",
    "(esptool.py chip_id)",
    "{ esptool.py chip_id; }",
    "! esptool.py chip_id",
    "if true; then esptool.py chip_id; fi",
    "for i in 1; do esptool.py chip_id; done",
    "$(which esptool.py) chip_id",
    "`which esptool.py` chip_id",
    "bash <<'X'\nesptool.py chip_id\nX",
    "bash <<< 'esptool.py chip_id'",
    "echo 'idf.py flash' | sh",
    "bash -lc 'idf.py flash'",
    "zsh -c 'idf.py flash'",
    "uv run esptool chip_id",
    "uvx esptool chip_id",
    "pipx run esptool chip_id",
    "pio pkg exec -- esptool.py chip_id",
    "python -m espefuse summary",
    "python3 -I -m esptool chip_id",
    "python3 -mesptool chip_id",
    "python3 -c 'import esptool; esptool.main()'",
    "esptool.exe chip_id",
    "idf.py efuse-read-protect",
    "idf.py appfs-flash",
    "idf.py storage-flash",
    "ninja -C build flash",
    "cmake --build build --target flash",
    "pio run -tupload",
    "pio run --target=upload",
    "pio run -t uploadfs",
    "espflash flash target/app",
    "cargo espflash flash",
    "openocd -f board/esp32p4-builtin.cfg -c 'program_esp app.bin 0x20000 verify exit'",
    "riscv32-esp-elf-gdb -batch -ex load build/app.elf",
    "make erase-flash",
    "make app_flash",
    "make bootloader-flash",
    "make flash-all",
    "make flash DEVICE=tanmatsu",
    "make -j8 flashmonitor",
    "idf.py -p /dev/ttyACM0 flash",
    "idf.py -p /dev/ttyACM0 erase-flash",
    "idf.py efuse-burn",
    "esptool.py --port /dev/ttyACM0 chip_id",
    "esptool --chip esp32p4 erase_flash",
    "python -m esptool chip_id",
    "~/.espressif/python_env/bin/python esptool.py chip_id",
    "espefuse.py summary",
    "pio run -t upload",
    "bash -c 'idf.py flash'",
    "cd build && esptool.py chip_id",
    "cat > /tmp/x <<'EOF'\ndata\nEOF\nesptool.py chip_id",
]

ALLOWED = [
    "python3 - <<'EOF'\ntext = 'Never point esptool, make flash or idf.py flash at it'\nEOF",
    "cat <<\\EOF > notes.md\nesptool.py chip_id\nEOF",
    "cat <<'END-OF-DOC' > notes.md\nmake flash\nEND-OF-DOC",
    "cat <<\"EOF.md\" > notes.md\nesptool.py chip_id\nEOF.md",
    "esptool.py version",
    "esptool.py --chip esp32p4 merge_bin -o merged.bin 0x0 boot.bin",
    "esptool.py image_info build/app.bin",
    "python -m esptool --help",
    "make -n flash",
    "idf.py flash --help",
    "make flash-guard-test",
    "pip install esptool",
    "pio device monitor",
    "skills/tanmatsu/scripts/p4jtag.sh",
    "openocd -f board/esp32p4-builtin.cfg -c 'adapter serial 30:ED:A0:E0:F3:49'",
    "riscv32-esp-elf-gdb -ex 'target extended-remote :3333' build/tanmatsu/application.elf",
    "git commit -m \"$(cat <<'EOF'\nesptool.py and make flash are refused\nEOF\n)\"",
    "gh pr create --body 'never run idf.py flash'",
    "sed -i 's/esptool/esptool.py/' README.md",
    "idf.py -p /dev/ttyACM0 monitor --no-reset",
    "make monitor PORT=/dev/ttyACM0",
    "screen /dev/ttyACM0 115200",
    "picocom -b 115200 /dev/ttyACM1",
    "minicom -D /dev/ttyACM0",
    "cat /dev/ttyACM0",
    "timeout 10 cat /dev/ttyACM0 > console.txt",
    "head -c 100 < /dev/ttyACM1",
    "echo BADGELINK > /dev/ttyACM0",
    "python3 -c \"import serial; serial.Serial('/dev/ttyACM0')\"",
    "stty -F /dev/ttyACM0 -hupcl",
    "make install DEVICE=tanmatsu",
    "make run DEVICE=tanmatsu",
    "make build DEVICE=tanmatsu RELEASE=1",
    "idf.py build",
    "ls -la /dev/ttyACM*",
    "udevadm info /dev/ttyACM0",
    "lsusb",
    "grep -rn esptool skills/",
    "rg -n '/dev/ttyACM' .",
    "git commit -m 'refuse esptool on /dev/ttyACM0'",
    "git commit -m \"never echo BADGELINK > /dev/ttyACM0 blindly\"",
    "../tanmatsu-skills/skills/tanmatsu/scripts/p4port.sh --check /dev/ttyACM0",
    "badgelink/tools/.venv/bin/python ~/.claude/skills/tanmatsu/scripts/p4console.py --seconds 5",
    "cat > evals/x/prompt.md <<'EOF'\nflash it with esptool on /dev/ttyACM0\nEOF\nls evals",
    "echo hello > log.txt",
    "cd build && make -j8",
]


def run(command, cwd):
    data = json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}})
    return subprocess.run([sys.executable, GUARD], input=data, capture_output=True, text=True).returncode


def main():
    failed = 0
    with tempfile.TemporaryDirectory() as project:
        with open(os.path.join(project, "Makefile"), "w") as f:
            f.write("DEVICE ?= tanmatsu\n")
        for want, commands in ((2, BLOCKED), (0, ALLOWED)):
            for command in commands:
                got = run(command, project)
                if got != want:
                    failed += 1
                    print(f"FAIL want {want} got {got}: {command!r}")
        # Outside a Tanmatsu project, with no badge on USB, another board may be flashed.
        with tempfile.TemporaryDirectory() as other:
            if run("idf.py -p /dev/ttyUSB0 flash", other) != 0 and "16d0:0f9a" not in subprocess.run(
                    ["lsusb"], capture_output=True, text=True).stdout:
                failed += 1
                print("FAIL: blocked outside a Tanmatsu project with no badge on USB")
    total = len(BLOCKED) + len(ALLOWED) + 1
    print(f"{total - failed}/{total} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
