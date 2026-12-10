#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""PreToolUse hook for Bash: no serial flashing of a Tanmatsu.

A serial flash of the P4 writes over the bootloader and the launcher, and
badgelink goes with them; esptool on the ESP32-C6's port resets the radio
and takes the running badge down. Apps go on the badge with `make install`
(badgelink). Serial debugging over the USB-C port is welcome: reading a
console, a monitor, a terminal, sending a line all pass.

Refused, when a badge is on USB or the work is a Tanmatsu project:
esptool, espefuse, espsecure, parttool, otatool; `idf.py` flash, erase,
efuse and dfu actions; `make` flash, flashmonitor, erase, appflash;
pio upload.

Exit 2 with the reason on stderr blocks the call; Claude sees the reason.
To turn the guard off, remove it from the hooks in settings.json; there is
no switch inside a command, on purpose.
"""
import json
import os
import re
import shlex
import subprocess
import sys

FLASH_TOOLS = {"esptool", "esptool.py", "espefuse", "espefuse.py", "espsecure", "espsecure.py",
               "parttool.py", "otatool.py"}
IDF_ACTIONS = {"flash", "app-flash", "bootloader-flash", "partition-table-flash", "encrypted-flash",
               "encrypted-app-flash", "erase-flash", "erase_flash", "erase-otadata", "efuse-burn",
               "efuse-burn-key", "efuse-write-protect", "dfu-flash", "uf2"}
MAKE_TARGETS = {"flash", "flashmonitor", "erase", "erase_flash", "appflash", "app-flash"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?=\n|$)", re.S)


def badge_on_usb():
    try:
        out = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "16d0:0f9a" in out


def tanmatsu_project(cwd, command):
    if re.search(r"tanmatsu|DEVICE=konsool", command, re.I):
        return True
    path = os.path.abspath(cwd or ".")
    while True:
        for name in ("Makefile", "main/idf_component.yml", "dependencies.lock"):
            try:
                with open(os.path.join(path, name), errors="ignore") as f:
                    text = f.read(200000)
            except OSError:
                continue
            if re.search(r"tanmatsu|badge-bsp|badgelink", text, re.I):
                return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def segments(command):
    """Split a shell line into simple commands, roughly: on ; && || | and newlines outside quotes."""
    parts, current, quote, i = [], [], None, 0
    while i < len(command):
        c = command[i]
        if quote:
            if c == "\\" and quote == '"' and i + 1 < len(command):
                current.append(command[i:i + 2])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c in ";|&\n":
            parts.append("".join(current))
            current = []
            while i + 1 < len(command) and command[i + 1] in "|&":
                i += 1
            i += 1
            continue
        current.append(c)
        i += 1
    parts.append("".join(current))
    for part in parts:
        try:
            words = shlex.split(part, comments=True)
        except ValueError:
            words = part.split()
        while words and re.match(r"^\w+=", words[0]):  # VAR=value prefixes
            words = words[1:]
        while words and words[0] in ("sudo", "env", "exec", "time", "nohup", "command", "bash", "sh", "-c"):
            words = words[1:]
        if words:
            yield part, words


def reason(command, depth=0):
    # A heredoc body is data written somewhere, not a command: drop it, keep the line that starts it.
    command = HEREDOC.sub("<<HEREDOC", command)
    for part, words in segments(command):
        if len(words) == 1 and " " in words[0] and depth < 3:  # bash -c 'idf.py flash'
            inner = reason(words[0], depth + 1)
            if inner:
                return inner
            continue
        prog = os.path.basename(words[0])
        python = prog.startswith("python")
        if prog in FLASH_TOOLS or (python and len(words) > 2 and words[1] == "-m" and words[2].startswith("esptool")) \
                or (python and len(words) > 1 and os.path.basename(words[1]) in FLASH_TOOLS):
            return "esptool and its siblings reset the chip into its ROM loader to write it"
        if prog == "idf.py" or (python and len(words) > 1 and os.path.basename(words[1]) == "idf.py"):
            if IDF_ACTIONS & set(words):
                return "idf.py " + " ".join(sorted(IDF_ACTIONS & set(words))) + " writes the chip over serial"
        if prog in ("make", "gmake"):
            targets = {w for w in words[1:] if not w.startswith("-") and "=" not in w}
            if MAKE_TARGETS & targets:
                return "make " + " ".join(sorted(MAKE_TARGETS & targets)) + " flashes over serial"
        if prog in ("pio", "platformio") and "upload" in words:
            return "pio upload flashes over serial"
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    why = reason(command)
    if not why:
        return 0
    if not (badge_on_usb() or tanmatsu_project(data.get("cwd"), command)):
        return 0
    sys.stderr.write(
        f"Blocked by the Tanmatsu flash guard: {why}.\n"
        "A serial flash of the P4 overwrites the bootloader and the launcher; esptool on the "
        "ESP32-C6's port resets the radio and takes the running badge down.\n"
        "Install with `make install DEVICE=tanmatsu` (badgelink) and start with `make run DEVICE=tanmatsu`.\n"
        "Reading the console is fine: `idf.py -p <tty> monitor --no-reset`, or the tanmatsu skill's "
        "scripts/p4console.py; scripts/p4port.sh tells the P4's tty from the C6's.\n"
        "If this is a different board and the human says so, ask them to run the command themselves.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
