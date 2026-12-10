#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""PreToolUse hook for Bash: no serial flashing of a Tanmatsu.

A serial flash of the P4 writes over the bootloader and the launcher, and
badgelink goes with them; esptool on the ESP32-C6's port resets the radio
and takes the running badge down. Apps go on the badge with `make install`
(badgelink). Serial debugging over the USB-C port is welcome: reading a
console, a monitor, a terminal, sending a line, OpenOCD and GDB all pass.

Refused, when a badge is on USB or the work is a Tanmatsu project:
- esptool, espefuse, espsecure, parttool, otatool, espflash, however
  started (python -m, uv run, pipx run, wrappers, subshells, $(...)),
  except esptool's offline commands (version, merge_bin, image_info,
  elf2image) without a port;
- flash, erase, efuse, upload and program targets of idf.py, make, ninja,
  cmake --build and pio;
- OpenOCD program and flash write/erase commands, GDB `load`.

It is a net for mistakes, not a sandbox. Exit 2 with the reason on stderr
blocks the call; Claude sees the reason. To turn the guard off, remove it
from the hooks in settings.json; there is no switch inside a command, on
purpose.
"""
import json
import os
import re
import shlex
import subprocess
import sys

FLASH_TOOLS = {"esptool", "espefuse", "espsecure", "parttool", "otatool", "espflash"}
ESPTOOL_OFFLINE = {"version", "merge_bin", "merge-bin", "image_info", "image-info", "elf2image", "--help", "-h"}
# A target that writes the chip: flash, app-flash, bootloader-flash, appfs-flash, flash-all, flashmonitor,
# erase-flash, erase_otadata, efuse-*, upload, uploadfs, program. Not flash-guard-test, not monitor.
WRITE_TARGET = re.compile(
    r"^([a-z]+[-_])*?(flash([-_]all)?|flashmonitor|appflash|erase([-_](flash|otadata|region))?|"
    r"efuse([-_][a-z]+)+|upload(fs)?|program)$", re.I)
TEXT_TOOLS = {"ls", "stat", "readlink", "realpath", "udevadm", "lsusb", "find", "file", "test", "[", "[[",
              "grep", "egrep", "fgrep", "rg", "ag", "git", "echo", "printf", "which", "type", "man", "gh",
              "cat", "less", "more", "head", "tail", "wc", "diff", "sed", "awk", "sort", "uniq", "cut", "tr",
              "vim", "vi", "nano", "code", "pip", "pip3", "pipx-list", "apt", "zypper", "dnf", "brew",
              "jq", "tee", "touch", "mkdir", "cp", "mv", "rm", "ln", "chmod", "basename", "dirname", "true", ":"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
# Wrappers: (name, options that take a value). The wrapped command follows the wrapper's own words.
WRAPPERS = {"sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U"}, "env": {"-u", "-C", "-S"},
            "timeout": {"-s", "-k", "--signal", "--kill-after"}, "nice": {"-n"}, "ionice": {"-c", "-n", "-p"},
            "stdbuf": {"-i", "-o", "-e"}, "watch": {"-n", "-d"}, "xargs": {"-I", "-n", "-P", "-d", "-a", "-L", "-s", "-E"},
            "nohup": set(), "time": set(), "command": set(), "builtin": set(), "exec": set(), "eval": set(),
            "chrt": set(), "taskset": set(), "strace": {"-o", "-e", "-p"}, "unbuffer": set(), "script": {"-c"}}
KEYWORDS = {"(", "{", "!", "then", "do", "else", "elif", "if", "while", "until", "fi", "done", "}", ")"}
HEREDOC = re.compile(r"<<(-?)\s*(\\?)(['\"]?)([^\s'\"<>;&|()]+)\3")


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


def scan(command):
    """Split a shell line into simple commands outside quotes and comments.

    Returns (segments, heredocs): each heredoc is (body, the segment that opened it).
    Splits on ; & | newlines, ( ) { } $( and backticks; collects heredoc bodies.
    """
    segs, heredocs, cur, quote, i, n = [], [], [], None, 0, len(command)
    subst = set()  # indexes of segments that are $(...) or `...`
    pending = []  # heredoc delimiters opened on the current line: (delim, strip_tabs, segment index)

    def end_segment():
        segs.append("".join(cur))
        cur.clear()

    while i < n:
        c = command[i]
        if quote == "'":
            if c == "'":
                quote = None
            cur.append(c)
            i += 1
            continue
        if quote == '"':
            if c == "\\" and i + 1 < n:
                cur.append(command[i:i + 2])
                i += 2
                continue
            if c == '"':
                quote = None
            elif c == "`" or command.startswith("$(", i):  # command substitution inside double quotes runs too
                end_segment()
                subst.add(len(segs))
                i += 1 if c == "`" else 2
                continue
            cur.append(c)
            i += 1
            continue
        if c in "'\"":
            quote = c
            cur.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            cur.append(command[i:i + 2])
            i += 2
            continue
        if c == "#" and (i == 0 or command[i - 1] in " \t\n;&|("):
            j = command.find("\n", i)
            i = n if j < 0 else j
            continue
        if command.startswith("<<<", i):
            cur.append("<<<")
            i += 3
            continue
        if command.startswith("<<", i):
            m = HEREDOC.match(command, i)
            if m:
                pending.append((m.group(4), m.group(1) == "-", len(segs)))
                cur.append(" <<HEREDOC ")
                i = m.end()
                continue
        if c == "\n":
            end_segment()
            i += 1
            for delim, strip, seg in pending:
                body = []
                while i < n:
                    j = command.find("\n", i)
                    line = command[i:] if j < 0 else command[i:j]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
                    body.append(line)
                heredocs.append(("\n".join(body), seg))
            pending = []
            continue
        if c in ";&|(){}`" or command.startswith("$(", i):
            end_segment()
            if c == "`" or command.startswith("$(", i):
                subst.add(len(segs))
            i += 2 if command.startswith("$(", i) else 1
            continue
        cur.append(c)
        i += 1
    end_segment()
    return [(s, k in subst) for k, s in enumerate(segs) if s.strip()], heredocs


def words_of(segment):
    try:
        words = shlex.split(segment, comments=False)
    except ValueError:
        words = segment.split()
    return words


def unwrap(words):
    """Drop keywords, VAR=value, wrappers with their options, and launchers; return the real command."""
    while words:
        w = words[0]
        base = os.path.basename(w)
        if w in KEYWORDS or re.match(r"^\w+=", w):
            words = words[1:]
        elif base in WRAPPERS:
            takes, words = WRAPPERS[base], words[1:]
            while words and (words[0].startswith("-") or re.match(r"^\w+=", words[0]) or
                             (base == "timeout" and re.match(r"^\d", words[0])) or
                             (base == "chrt" and words[0].isdigit()) or (base == "taskset" and re.match(r"^[0-9a-fx,]+$", words[0]))):
                opt = words[0]
                words = words[1:]
                if opt in takes and words:
                    words = words[1:]
        elif base in ("uv", "poetry", "pdm", "hatch", "rye") and len(words) > 1 and words[1] in ("run", "exec"):
            words = [x for x in words[2:] if True]
            while words and words[0].startswith("-"):
                words = words[1:]
        elif base in ("uvx", "pipx") or (base == "pipx" and len(words) > 1):
            words = words[1:]
            if words and words[0] == "run":
                words = words[1:]
            while words and words[0].startswith("-"):
                words = words[1:]
        elif base in ("pio", "platformio") and words[1:3] == ["pkg", "exec"]:
            words = words[3:]
            while words and (words[0].startswith("-")):
                words = words[1:]
        elif base == "cargo" and len(words) > 1 and words[1] == "espflash":
            words = words[1:]
        else:
            break
    return words


def tool_name(word):
    base = os.path.basename(word)
    return re.sub(r"\.(py|exe)$", "", base)


def flash_tool_reason(words):
    """words[0] is a flash tool: refuse unless it is esptool offline."""
    tool = tool_name(words[0])
    rest = words[1:]
    if tool == "esptool":
        named_port = any(w in ("-p", "--port") or w.startswith("--port=") for w in rest)
        sub = [w for w in rest if not w.startswith("-") and not re.match(r"^(esp32\w*|auto|\d+)$", w)]
        if not named_port and (any(w in ("--help", "-h", "version") for w in rest) or
                               (sub and sub[0] in ESPTOOL_OFFLINE)):
            return None
    if tool == "espflash" and rest[:1] and rest[0] in ("monitor", "completions", "--help", "-h", "save-image", "partition-table"):
        return None
    return f"{tool} writes or resets the chip over serial"


def reason(command, depth=0):
    if depth > 3:
        return None
    segs, heredocs = scan(command)
    feeds_shell = feeds_python = False
    for seg, is_subst in segs:
        words = unwrap(words_of(seg))
        if not words:
            continue
        if is_subst and words[0] in ("which", "command", "type", "realpath", "readlink") and \
                any(tool_name(w) in FLASH_TOOLS for w in words[1:]):
            return "running a flash tool found by $(which ...) writes or resets the chip"
        prog = os.path.basename(words[0])
        tool = tool_name(words[0])
        python = re.match(r"^python[\d.]*$", prog) is not None

        # bash -c '...', bash -lc '...', or a shell reading stdin
        if prog in SHELLS:
            for k, w in enumerate(words[1:], 1):
                if re.match(r"^-[a-z]*c[a-z]*$", w) and k + 1 < len(words):
                    inner = reason(words[k + 1], depth + 1)
                    if inner:
                        return inner
                    break
            else:
                if "<<<" in words or not any(not w.startswith(("-", "<")) for w in words[1:]):
                    feeds_shell = True
            continue

        if tool in FLASH_TOOLS:
            why = flash_tool_reason(words)
            if why:
                return why
            continue
        if python:
            k = 1
            while k < len(words) and words[k].startswith("-") and words[k] not in ("-m", "-c") \
                    and not words[k].startswith("-m") and not words[k].startswith("-c"):
                k += 1
            if k < len(words):
                w = words[k]
                mod = words[k + 1] if w == "-m" and k + 1 < len(words) else (w[2:] if w.startswith("-m") and len(w) > 2 else None)
                if mod and tool_name(mod.split(".")[0]) in FLASH_TOOLS:
                    why = flash_tool_reason([mod] + words[k + 2 if w == "-m" else k + 1:])
                    if why:
                        return why
                    continue
                code = words[k + 1] if w == "-c" and k + 1 < len(words) else (w[2:] if w.startswith("-c") and len(w) > 2 else None)
                if code and re.search(r"\b(import|from)\s+(esptool|espefuse|espsecure)\b", code):
                    return "python code that runs esptool writes or resets the chip"
                if not w.startswith("-") and tool_name(w) in FLASH_TOOLS:
                    why = flash_tool_reason(words[k:])
                    if why:
                        return why
                    continue
                if not w.startswith("-") and os.path.basename(w) == "idf.py":
                    words, prog = words[k:], "idf.py"
                if w == "-" or w.startswith("<"):
                    feeds_python = True
            elif len(words) == 1:
                feeds_python = True
        if tool == "idf" or prog == "idf.py":
            if not any(w in ("--help", "-h") for w in words):
                hits = [w for w in words[1:] if not w.startswith("-") and WRITE_TARGET.match(w)]
                if hits:
                    return f"idf.py {' '.join(hits)} writes the chip over serial"
            continue
        if prog in ("make", "gmake", "ninja"):
            if any(w in ("-n", "--dry-run", "--just-print", "--recon") for w in words) and prog != "ninja":
                continue
            skip = {"-C", "-f", "--file", "-j", "-l", "-o", "-W", "-I", "-d"} if prog != "ninja" else {"-C", "-f", "-j", "-k", "-l", "-d", "-t", "-w"}
            targets, k = [], 1
            while k < len(words):
                w = words[k]
                if w in skip:
                    k += 2
                    continue
                if not w.startswith("-") and "=" not in w:
                    targets.append(w)
                k += 1
            hits = [t for t in targets if WRITE_TARGET.match(t)]
            if hits:
                return f"{prog} {' '.join(hits)} flashes over serial"
            continue
        if prog == "cmake" and "--build" in words:
            for k, w in enumerate(words):
                tgt = None
                if w in ("--target", "-t") and k + 1 < len(words):
                    tgt = words[k + 1]
                elif w.startswith("--target="):
                    tgt = w.split("=", 1)[1]
                if tgt and any(WRITE_TARGET.match(t) for t in tgt.split(",")):
                    return f"cmake --build --target {tgt} flashes over serial"
            continue
        if prog in ("pio", "platformio"):
            if any(w in ("--help", "-h") for w in words):
                continue
            for k, w in enumerate(words):
                tgt = None
                if w in ("-t", "--target") and k + 1 < len(words):
                    tgt = words[k + 1]
                elif w.startswith("--target="):
                    tgt = w.split("=", 1)[1]
                elif re.match(r"^-t\w", w):
                    tgt = w[2:]
                if tgt and WRITE_TARGET.match(tgt):
                    return f"pio -t {tgt} flashes over serial"
            continue
        if prog == "openocd":
            text = " ".join(words)
            if re.search(r"\bprogram(_esp\w*)?\b|\bflash\s+(write|erase|write_image|write_bank|protect)\b", text):
                return "openocd program or flash write writes the chip"
            continue
        if re.match(r"^(riscv32|xtensa)-esp\w*-elf-gdb$|^gdb(-multiarch)?$", prog):
            for k, w in enumerate(words[:-1]):
                if w in ("-ex", "--eval-command") and re.match(r"^\s*(load|monitor\s+program|monitor\s+flash\s+write)\b",
                                                             words[k + 1]):
                    return "gdb load writes the chip"
            continue
        if prog in TEXT_TOOLS or prog in ("pip", "pip3"):
            continue
        # Anything else: a flash tool as an argument (xargs, find -exec, a custom runner).
        for w in words[1:]:
            if tool_name(w) in FLASH_TOOLS and not w.startswith("-"):
                why = flash_tool_reason([w] + words[words.index(w) + 1:])
                if why:
                    return why
    # Python fed on stdin: check its imports, not its text as shell.
    if feeds_python:
        for body, _ in heredocs:
            if re.search(r"^\s*(import|from)\s+(esptool|espefuse|espsecure)\b", body, re.M):
                return "python code that runs esptool writes or resets the chip"
    # Text fed to a shell on stdin is a script: check it too.
    if feeds_shell:
        for body, _ in heredocs:
            inner = reason(body, depth + 1)
            if inner:
                return inner
        for m in re.finditer(r"<<<\s*('([^']*)'|\"((?:\\.|[^\"\\])*)\"|(\S+))", command):
            inner = reason(next(g for g in m.groups()[1:] if g is not None), depth + 1)
            if inner:
                return inner
        if "|" in command:
            for m in re.finditer(r"'([^']*)'|\"((?:\\.|[^\"\\])*)\"", command):
                inner = reason(m.group(1) if m.group(1) is not None else m.group(2), depth + 1)
                if inner:
                    return inner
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
        "scripts/p4console.py; scripts/p4port.sh tells the P4's tty from the C6's. JTAG: scripts/p4jtag.sh.\n"
        "If this is a different board and the human says so, ask them to run the command themselves.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
