#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""PreToolUse hook for Bash: keep serial tools away from a Tanmatsu.

A connected Tanmatsu shows up to two 303a:1001 serial devices: the ESP32-C6
radio, and the ESP32-P4's console while an app runs. Opening the C6's resets
the radio and takes the running badge down; a serial flash of the P4 writes
over the bootloader and the launcher, and badgelink goes with them. Apps go
on the badge with `make install` (badgelink), never over a tty.

Refused, when a badge is on USB or the work is a Tanmatsu project:
- esptool, espefuse, espsecure, parttool, otatool; `idf.py` flash, monitor,
  erase; `make` flash, flashmonitor, monitor, erase, appflash; pio upload.
- A command that opens /dev/ttyACM*, /dev/serial/by-* or rfc2217://, except
  for listing it (ls, stat, readlink, realpath, udevadm, lsusb, find) and
  for the tanmatsu skill's p4port.sh and p4console.py, which identify the
  P4's console first.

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
IDF_ACTIONS = {"flash", "app-flash", "bootloader-flash", "partition-table-flash", "monitor",
               "erase-flash", "erase_flash", "erase-otadata", "efuse-burn", "dfu-flash", "uf2"}
MAKE_TARGETS = {"flash", "flashmonitor", "monitor", "erase", "erase_flash", "appflash", "app-flash"}
SERIAL_TOOLS = {"picocom", "minicom", "screen", "tio", "cu", "miniterm", "miniterm.py", "putty",
                "socat", "stty", "pio", "platformio"}
TTY = re.compile(r"/dev/tty(ACM|USB)\d*|/dev/serial/by-(id|path)|rfc2217://")
TTY_WORD = re.compile(r"^(/dev/tty(ACM|USB)\d*|/dev/serial/by-(id|path)|rfc2217://)")
# Programs that only list a device or handle text that names one.
TEXT_TOOLS = {"ls", "stat", "readlink", "realpath", "udevadm", "lsusb", "find", "file", "test", "[",
              "grep", "egrep", "fgrep", "rg", "git", "echo", "printf", "which", "type", "man", "gh"}
REDIRECT = re.compile(r"[<>]\s*&?\s*(/dev/tty(ACM|USB)\d*|/dev/serial/by-(id|path))")
IDENTIFY = re.compile(r"(^|/)(p4port\.sh|p4console\.py)$")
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
    unquoted = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "''", command)
    if REDIRECT.search(unquoted):
        return "this command writes to or reads from a serial port of the badge"
    for part, words in segments(command):
        if len(words) == 1 and " " in words[0] and depth < 3:  # bash -c 'idf.py flash'
            inner = reason(words[0], depth + 1)
            if inner:
                return inner
            continue
        prog = os.path.basename(words[0])
        if IDENTIFY.search(words[0]):
            continue
        python = prog.startswith("python")
        if prog in FLASH_TOOLS or (python and len(words) > 2 and words[1] == "-m" and words[2].startswith("esptool")) \
                or (python and len(words) > 1 and os.path.basename(words[1]) in FLASH_TOOLS):
            return "esptool and its siblings open the serial port"
        if prog == "idf.py" or (python and len(words) > 1 and os.path.basename(words[1]) == "idf.py"):
            if IDF_ACTIONS & set(words):
                return "idf.py " + " ".join(sorted(IDF_ACTIONS & set(words))) + " uses the serial port"
        if prog in ("make", "gmake"):
            targets = {w for w in words[1:] if not w.startswith("-") and "=" not in w}
            if MAKE_TARGETS & targets:
                return "make " + " ".join(sorted(MAKE_TARGETS & targets)) + " uses the serial port"
        if prog in ("pio", "platformio") and "upload" in words:
            return "pio upload uses the serial port"
        if prog in TEXT_TOOLS:
            continue
        if prog in SERIAL_TOOLS and (TTY.search(part) or prog in ("picocom", "minicom", "tio", "miniterm", "miniterm.py")):
            return f"{prog} opens a serial port"
        if any(TTY_WORD.match(w) for w in words[1:]) or (python and TTY.search(part)):
            return "this command opens a serial port of the badge"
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
        "On a Tanmatsu, a 303a:1001 tty may be the ESP32-C6 radio: opening it resets the radio "
        "and takes the running badge down. A serial flash of the P4 overwrites the launcher.\n"
        "Install with `make install DEVICE=tanmatsu` (badgelink) and start with `make run DEVICE=tanmatsu`.\n"
        "To read the P4's console: the tanmatsu skill's scripts/p4port.sh --learn (BadgeLink mode), "
        "then scripts/p4console.py, which open only the identified port.\n"
        "If this is a different board and the human says so, ask them to run the command themselves.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
