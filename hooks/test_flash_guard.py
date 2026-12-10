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
