#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""MCP server for a Tanmatsu badge on this machine's USB: share it safely.

Several Claude sessions often work on Tanmatsu apps at once, with one badge.
This server gives them:

- a claim (badge_claim / badge_release), kept in a file that every session's
  server reads, so "is the badge free?" has one answer. The claim belongs to
  the server process that made it (a random token), not to a name: another
  session cannot act on it by giving the same name;
- badgelink without collisions: one badgelink command at a time, and none
  but a read (appfs_list, appfs_verify, fs_list, fs_stat) while another
  session holds the badge;
- an AppFS install that checks the room before badgelink deletes the old
  copy, refuses apps over 50 pages, and warns when the card holds another
  build of the app (the launcher can copy that one over the install);
- the P4's console, read without a reset, found by the tanmatsu skill's
  p4port.sh;
- the way back with nobody at the badge: badgelink_mode asks the launcher
  for BadgeLink mode, and badge_recover sends a hung app to the launcher
  over JTAG (p4jtag.sh). It writes one register, never the flash;
- the SD card guarded: it holds every port's game data, saves and logs, so
  a write there needs a claim that names the folder. The internal FAT
  (/int) is a playground: writes there need no claim.

It has no flash tool: apps go on the badge over badgelink only. Deleting an
app or a file is left to the human.

Standard library only; badgelink comes from a badgelink checkout (its
tools/.venv). The console tools need no venv. MCP over stdio, newline-delimited JSON-RPC 2.0.

Environment:
  TANMATSU_BADGELINK    path to badgelink.sh (default: the project's
                        badgelink/tools/badgelink.sh, else the first one with
                        a .venv under ~/Projects/*/badgelink)
  TANMATSU_BADGE_STATE  folder for the lock files
                        (default ~/.local/state/tanmatsu-badge)
  TANMATSU_LSUSB        lsusb command (tests)
  TANMATSU_SCRIPTS      folder of p4port.sh, p4console.py and p4jtag.sh (tests)
"""
import base64
import cmath
import contextlib
import fcntl
import glob
import json
import math
import os
import re
import secrets
import shlex
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
import zlib

VERSION = "0.11.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
SCRIPTS = os.environ.get("TANMATSU_SCRIPTS") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "tanmatsu", "scripts")
RESTART = "bsp_device_restart_to_launcher"
RECOVER_REACH = 8192  # bytes of code read on each side when another build of the app runs
# rom_reset: where the launcher's bootloader keeps the app to start (rtc_retain_mem_t.custom at SOC_RTC_DRAM_LOW +
# 12; bsp_device_restart_to_launcher clears the same 8 bytes), the ROM's software_reset (esp32p4.rom.ld, the same
# in rom.eco5.ld) and an address in the RAM the ROM keeps for its own stacks.
RETAIN_CUSTOM = 0x5010800C
ROM_RESET = 0x4FC00094
ROM_STACK = 0x4FF3E800
PAGE = 65536
MAX_PAGES = 50
UPLOAD_BYTES_PER_S = 50_000  # badgelink measured 60 to 73 KB/s; leave room
STATE = os.environ.get("TANMATSU_BADGE_STATE") or os.path.expanduser("~/.local/state/tanmatsu-badge")
CLAIM_FILE = os.path.join(STATE, "claim.json")
CLAIM_LOCK = os.path.join(STATE, "claim.lock")
QUEUE_FILE = os.path.join(STATE, "queue.json")  # sessions in badge_claim with wait_seconds, oldest first
USB_LOCK = os.path.join(STATE, "usb.lock")
P4PORT_SHARED = os.path.join(STATE, "p4port")  # the P4's learned USB port, for every project on this machine
P4PORT_FILES = (".p4_usb_port", ".p4_serials", ".not_p4_serials")
MEDIA = os.path.join(STATE, "media")  # the last pictures and recordings of badge_look and badge_listen
CAMERA_LOCK = os.path.join(STATE, "camera.lock")
MIC_LOCK = os.path.join(STATE, "mic.lock")
FFMPEG = os.environ.get("TANMATSU_FFMPEG") or "ffmpeg"
V4L2CTL = os.environ.get("TANMATSU_V4L2CTL") or "v4l2-ctl"
VIDEO_SYS = os.environ.get("TANMATSU_VIDEO_SYS") or "/sys/class/video4linux"
TOKEN = secrets.token_hex(16)  # this server process, so this session


class Refused(Exception):
    pass


# --- where things are -------------------------------------------------------

def project_dir(args):
    return os.path.abspath(args.get("project_dir") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def host_path(args, path):
    return os.path.normpath(os.path.join(project_dir(args), os.path.expanduser(path)))


def badgelink_sh(args):
    env = os.environ.get("TANMATSU_BADGELINK")
    if env:
        return env
    own = os.path.join(project_dir(args), "badgelink", "tools", "badgelink.sh")
    if os.path.exists(own):
        return own
    for path in sorted(glob.glob(os.path.expanduser("~/Projects/*/badgelink/tools/badgelink.sh"))):
        if os.path.isdir(os.path.join(os.path.dirname(path), ".venv")):
            return path
    raise Refused("no badgelink found: run `make badgelink` in the project, or set TANMATSU_BADGELINK")


def venv_python(args):
    py = os.path.join(os.path.dirname(badgelink_sh(args)), ".venv", "bin", "python")
    if not os.path.exists(py):
        raise Refused(f"badgelink has no .venv ({py}): run its tools/install.sh")
    return py


def plain(name, value):
    value = str(value)
    if not value or value.startswith("-") or "\n" in value:
        raise Refused(f"{name} must be a plain value, not empty and not starting with '-': {value!r}")
    return value


# --- the badge on USB ---------------------------------------------------------

def lsusb():
    cmd = shlex.split(os.environ.get("TANMATSU_LSUSB", "lsusb"))
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def usb_mode():
    out = lsusb()
    if "16d0:0f9a" in out:
        return "badgelink"
    if "303a:1001" in out:
        return "debug"
    return "absent"


def wait_usb(mode, seconds):
    """True once the badge shows `mode` on USB ("present": any mode), within `seconds`."""
    deadline = time.time() + seconds
    while True:
        now = usb_mode()
        if now == mode or (mode == "present" and now != "absent"):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.5)


def ttys():
    found = {}
    for path in sorted(glob.glob("/dev/serial/by-path/*")):
        found.setdefault(os.path.realpath(path), path)
    for tty in glob.glob("/dev/ttyACM*"):
        found.setdefault(tty, tty)
    return [f"{tty} ({name})" if name != tty else tty for tty, name in sorted(found.items())]


# --- the claim ------------------------------------------------------------------

@contextlib.contextmanager
def locked(path, wait=60, what="the claim file"):
    os.makedirs(STATE, exist_ok=True)
    with open(path, "a") as f:
        deadline = time.time() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() > deadline:
                    raise Refused(f"{what} has been busy for over {wait} s; try again later")
                time.sleep(0.2)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_claim():
    try:
        with open(CLAIM_FILE) as f:
            claim = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(claim, dict) or not isinstance(claim.get("expires"), (int, float)):
        return None
    if claim["expires"] < time.time():
        return None
    return claim


def write_claim(claim):
    fd, tmp = tempfile.mkstemp(dir=STATE, prefix=".claim-")
    with os.fdopen(fd, "w") as f:
        json.dump(claim, f)
    os.replace(tmp, CLAIM_FILE)


QUEUE_LIVE = 10    # seconds: a session that asked this recently is waiting now
QUEUE_KEEP = 180   # seconds: this long after its wait ran out a session keeps its place


def read_queue():
    """The sessions that wait for the badge, oldest first. One whose wait ran out keeps its place for
    QUEUE_KEEP seconds, so that it can claim again without going to the back; after that it is gone."""
    try:
        with open(QUEUE_FILE) as f:
            queue = json.load(f)
    except (OSError, ValueError):
        return []
    now = time.time()
    return [w for w in queue if isinstance(w, dict) and isinstance(w.get("seen"), (int, float))
            and now - QUEUE_KEEP < w["seen"] and w.get("token")] if isinstance(queue, list) else []


def waits_now(waiter):
    """Is this session in badge_claim now? One that only keeps its place does not hold up the others."""
    return time.time() - QUEUE_LIVE < waiter["seen"]


def write_queue(queue):
    fd, tmp = tempfile.mkstemp(dir=STATE, prefix=".queue-")
    with os.fdopen(fd, "w") as f:
        json.dump(queue, f)
    os.replace(tmp, QUEUE_FILE)


def queue_text(queue):
    now = time.time()
    return ", ".join(f"{w.get('holder', '?')} ({int(now - w.get('since', now))} s"
                     + ("" if waits_now(w) else ", place kept") + ")" for w in queue)


def claim_text(claim):
    if not claim:
        return "free"
    left = max(0, int((claim["expires"] - time.time()) / 60))
    return f"held by {claim.get('holder')} ({claim.get('purpose')}), about {left} min left"


def mine(claim):
    return bool(claim) and claim.get("token") == TOKEN


def need_claim(seconds=0):
    """The claim must be this session's, with at least `seconds` left."""
    claim = read_claim()
    if not mine(claim):
        raise Refused(f"claim the badge first (badge_claim); it is {claim_text(claim)}")
    if claim["expires"] - time.time() < seconds:
        raise Refused(f"your claim ends in {int(claim['expires'] - time.time())} s and this needs about "
                      f"{int(seconds)} s: claim again with more minutes")
    return claim


def not_held_by_other():
    claim = read_claim()
    if claim and not mine(claim):
        raise Refused(f"the badge is {claim_text(claim)}; wait, or ask that session")


def anyone():
    """The guard of a listing: it changes nothing, so another session's claim does not stop it."""


# --- running badgelink ------------------------------------------------------------

def run_group(cmd, timeout, **kw):
    """Run cmd in its own process group; on timeout kill the whole group and wait."""
    # errors="replace": a console that restarts sends bytes that are no UTF-8, and a
    # tool must not end on them (badgelink_mode, 2026-12-19).
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                         start_new_session=True, **kw)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        raise Refused(f"{os.path.basename(cmd[0])} {' '.join(cmd[1:3])} took over {timeout} s and was stopped: "
                      f"{(out or '')[-500:]}")
    return p.returncode, (out or "").strip()


def badgelink(args, *words, timeout=600, guard=None):
    """One badgelink command, under the USB lock. guard() runs under the lock, just before."""
    if usb_mode() != "badgelink":
        raise Refused(f"the badge is not in BadgeLink mode (USB: {usb_mode()}). Return to the launcher "
                      "home screen and press the purple diamond, or console_read with send=BADGELINK "
                      "while the launcher runs in debug mode")
    with locked(USB_LOCK, what="another badgelink command"):
        (guard or not_held_by_other)()
        code, out = run_group([badgelink_sh(args), *words], timeout)
    if code != 0:
        raise Refused(f"badgelink {' '.join(words[:2])} failed ({code}): {out[-2000:]}")
    return out


def appfs_room(args, guard=None):
    usage = badgelink(args, "appfs", "usage", guard=guard)
    m = re.search(r"Usage:\s*(\d+)K\s*/\s*(\d+)K", usage)
    if not m:
        raise Refused(f"cannot read appfs usage: {usage}")
    used_k, total_k = int(m.group(1)), int(m.group(2))
    return used_k, total_k, badgelink(args, "appfs", "list", guard=guard)


def table_rows(listing):
    """The rows of a badgelink table (cells joined by " | "), without its header."""
    return [[c.strip() for c in line.split("|")] for line in listing.splitlines() if "|" in line][1:]


def stat_size(args, path, guard):
    """Size of a file on the badge, or None when it is not there."""
    try:
        out = badgelink(args, "fs", "stat", path, timeout=30, guard=guard)
    except Refused:
        return None
    m = re.search(r"^Size:\s*(\d+)", out, re.M)
    return int(m.group(1)) if m and "directory" not in out else None


def card_executables(args, folder, guard):
    """The names `metadata.json` in `folder` gives as `application[].executable`, or None when it
    cannot be read. The launcher copies only that file to AppFS; other .bin files are assets."""
    size = stat_size(args, f"{folder}/metadata.json", guard)
    if size is None or size > 256 * 1024:
        return None
    with tempfile.TemporaryDirectory(prefix="tanmatsu-mcp-") as tmp:
        dest = os.path.join(tmp, "metadata.json")
        try:
            badgelink(args, "fs", "download", f"{folder}/metadata.json", dest, timeout=60, guard=guard)
            with open(dest, encoding="utf-8") as f:
                entries = json.load(f).get("application")
        except (Refused, OSError, ValueError, AttributeError):
            return None
    if not isinstance(entries, list):
        return None
    names = {str(e["executable"]).lower() for e in entries if isinstance(e, dict) and e.get("executable")}
    return names or None


def card_copies(args, slug, guard):
    """The app's binary in the launcher's app folders: [(path, size, sure)]. `sure` is False when
    metadata.json did not name the executable and the folder holds more than one .bin."""
    found = []
    for root in ("/sd/apps", "/int/apps"):
        folder = f"{root}/{slug}"
        try:
            listing = badgelink(args, "fs", "list", folder, timeout=30, guard=guard)
        except Refused:
            continue
        files = [os.path.basename(r[1]) for r in table_rows(listing) if len(r) == 2 and r[0] == "file"]
        bins = [name for name in files if name.lower().endswith(".bin")]
        named = card_executables(args, folder, guard) if "metadata.json" in files and bins else None
        if named:
            bins = [name for name in files if name.lower() in named]
        for name in bins:
            size = stat_size(args, f"{folder}/{name}", guard)
            if size is not None:
                found.append((f"{folder}/{name}", size, bool(named) or len(bins) == 1))
    return found


def appfs_matches(args, slug, path, guard):
    """One line: is the app in AppFS this file, by CRC-32?"""
    try:
        out = badgelink(args, "--timeout", "30", "appfs", "crc32", slug, timeout=90, guard=guard)
    except Refused as e:
        return f"AppFS crc32 of {slug} not read: {str(e)[-300:]}"
    m = re.search(r"\b0x([0-9a-fA-F]{8})\b", out)
    if not m:
        return f"AppFS crc32 of {slug} not read: {out[-300:]}"
    crc = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            crc = zlib.crc32(chunk, crc)
    if int(m.group(1), 16) == crc:
        return f"AppFS holds this file: crc32 0x{crc:08x}"
    text = f"AppFS holds ANOTHER build: its crc32 is 0x{m.group(1).lower()}, the file's 0x{crc:08x}"
    with contextlib.suppress(Refused):
        size = re.search(r"^Size:\s*(\d+)", badgelink(args, "appfs", "stat", slug, timeout=30, guard=guard), re.M)
        if size and int(size.group(1)) == os.path.getsize(path):
            text += (f". Both are {size.group(1)} bytes: it can be the same source built elsewhere (a CI build and "
                     "a local build never match byte for byte: paths and build times are in the binary)")
        elif size:
            text += f". It is {size.group(1)} bytes, the file {os.path.getsize(path)}"
    return text


def old_pages(listing, slug):
    for line in listing.splitlines():
        cells = [c.strip() for c in line.split("|")] if "|" in line else line.split()
        if cells and cells[0] == slug and cells[-1].rstrip("K").isdigit():
            return (int(cells[-1].rstrip("K")) + 63) // 64
    return 0


# --- tools --------------------------------------------------------------------

def t_status(args):
    claim = read_claim()
    lines = [f"USB: {usb_mode()}", f"claim: {claim_text(claim)}" + (" (this session's: yours only if that holder name is yours)"
                                                                       if mine(claim) else "")]
    if mine(claim):
        lines.append("your SD folders: " + (", ".join(claim.get("sd_folders") or []) or "none"))
    queue = read_queue()
    if queue:
        lines.append("waiting for it, oldest first: " + queue_text(queue))
    tty = ttys()
    if tty:
        lines.append("ttys: " + "; ".join(tty))
        lines.append("Which tty is the P4's: console_find (p4port.sh). The other 303a:1001 may be the ESP32-C6.")
    return "\n".join(lines)


def sd_folder(folder):
    folder = "/" + os.path.normpath(str(folder)).strip("/")
    parts = folder.lower().split("/")[1:]
    deep_enough = parts[:1] == ["sd"] and (len(parts) >= 3 if parts[1:2] == ["apps"] else len(parts) >= 2)
    if not deep_enough:
        raise Refused(f"sd_folders must be your own folders: /sd/<game> or /sd/apps/<slug>, not {folder}")
    return folder.lower()


def t_claim(args):
    holder = str(args.get("holder") or "").strip()
    purpose = str(args.get("purpose") or "").strip()
    if not holder or not purpose:
        raise Refused("give `holder` (your session's name, for the others to read) and `purpose`")
    try:
        minutes = max(1, min(int(args.get("minutes") or 15), 120))
    except (TypeError, ValueError):
        raise Refused("minutes must be a number from 1 to 120")
    folders = args.get("sd_folders") or []
    if not isinstance(folders, list):
        raise Refused("sd_folders must be a list of folders")
    folders = [sd_folder(f) for f in folders]
    try:
        wait = max(0.0, min(float(args.get("wait_seconds") or 0), 600.0))
    except (TypeError, ValueError):
        raise Refused("wait_seconds must be a number from 0 to 600")
    started = time.time()
    deadline = started + wait
    while True:
        with locked(CLAIM_LOCK):
            claim = read_claim()
            queue = read_queue()
            me = next((w for w in queue if w["token"] == TOKEN), None)
            ahead = [w for w in (queue[:queue.index(me)] if me else queue) if w["token"] != TOKEN and waits_now(w)]
            last = time.time() >= deadline
            if mine(claim) and claim.get("holder") != holder:
                # Sub-agents of one session share its server and so its token: the name tells them apart.
                raise Refused(f"the badge is {claim_text(claim)}, by this same session under the name "
                              f"{claim.get('holder')!r}, and you claim as {holder!r}. If that is another "
                              "sub-agent of your session, wait until badge_status says free; if it is you, "
                              "claim with the same holder name or release first")
            if mine(claim) or (not claim and not ahead):
                write_claim({"holder": holder, "purpose": purpose, "sd_folders": folders, "token": TOKEN,
                             "since": time.time(), "expires": time.time() + 60 * minutes})
                write_queue([w for w in queue if w["token"] != TOKEN])
                break
            if me and wait:
                me["seen"] = time.time()
                me["holder"] = holder
                write_queue(queue)
            elif not me and not last:
                write_queue(queue + [{"token": TOKEN, "holder": holder, "since": started, "seen": time.time()}])
        if last:
            kept = (f". Your place in the queue is kept for {QUEUE_KEEP // 60} min: claim again with wait_seconds"
                    if wait else "")
            if claim:
                raise Refused(f"the badge is {claim_text(claim)}" + (f", still after {int(wait)} s" if wait else "")
                              + kept)
            raise Refused(f"the badge is free, but {queue_text(ahead)} waited for it first"
                          + (kept if wait else ". Claim with wait_seconds to queue behind"))
        time.sleep(min(2.0, max(0.1, deadline - time.time())))
    sd = f" SD writes allowed in: {', '.join(folders)}." if folders else " No SD folder named: SD writes refused."
    return f"claimed by {holder} for {minutes} min: {purpose}.{sd} Call badge_release when done."


def t_release(args):
    with locked(CLAIM_LOCK):
        claim = read_claim()
        if not claim:
            return "the badge was not claimed"
        if not mine(claim):
            raise Refused(f"the badge is {claim_text(claim)}, not yours to release")
        os.remove(CLAIM_FILE)
    if usb_mode() == "debug":
        return ("released, but USB: debug: an app still runs or the launcher is in debug mode. The next session "
                "cannot install until the badge is in BadgeLink mode (badgelink_mode; badge_recover for an app "
                "that does not leave). Tell the sessions waiting for it.")
    return "released. Tell the sessions waiting for it, with the AppFS numbers (appfs_list)."


def t_appfs_list(args):
    used_k, total_k, listing = appfs_room(args, guard=anyone)
    return f"{used_k}K of {total_k}K used, {(total_k - used_k) // 64} pages of 64K free\n{listing}"


def t_install(args):
    path = host_path(args, args["file"])
    slug = plain("slug", args["slug"])
    title = plain("title", args.get("title") or slug)
    version = plain("version", args.get("version") or 1)
    if not os.path.isfile(path):
        raise Refused(f"no file {path}")
    size = os.path.getsize(path)
    need = (size + PAGE - 1) // PAGE
    if need > MAX_PAGES:
        raise Refused(f"{size} bytes is {need} pages; the bootloader starts at most {MAX_PAGES}")
    seconds = size / UPLOAD_BYTES_PER_S + 30
    guard = lambda: need_claim(seconds)
    guard()
    used_k, total_k, listing = appfs_room(args, guard=guard)
    free = (total_k - used_k) // 64
    old = old_pages(listing, slug)
    if need > free + old:
        raise Refused(f"{need} pages needed, {free} free plus {old} of the old {slug}: {need - free - old} short. "
                      "Nothing was deleted. Ask the human which app may go (appfs_list), and tell the other sessions")
    out = badgelink(args, "appfs", "upload", slug, title, version, path, timeout=seconds * 3, guard=guard)
    age = max(0, int(time.time() - os.path.getmtime(path)))
    built = f"{age} s" if age < 120 else f"{age // 60} min" if age < 7200 else f"{age // 3600} h"
    lines = [f"installed {slug}: {size} bytes, {need} pages; {free + old - need} pages left",
             f"from {path}, built {built} ago", out[-500:]]
    with contextlib.suppress(Refused):
        row = [r for r in table_rows(badgelink(args, "appfs", "list", guard=guard)) if r and r[0] == slug]
        if row:
            lines.append("AppFS now: " + " | ".join(row[0]))
    lines.append(appfs_matches(args, slug, path, guard))
    for copy, copy_size, sure in card_copies(args, slug, guard):
        same = copy_size == size
        if sure and args.get("update_card_copy"):
            # Also when the size is the same: a fix can keep the size, and the size is all that is known of the copy.
            try:
                badgelink(args, "fs", "upload", copy, path, timeout=seconds * 3, guard=upload_guard(copy, seconds))
                lines.append(f"{copy} replaced by this build (it was {copy_size} bytes)")
            except Refused as e:
                lines.append(f"WARNING: {copy} ({copy_size} bytes"
                             f"{', the same size, perhaps this build' if same else ', another build'}) "
                             f"was not replaced: {e}")
        elif same:
            lines.append(f"{copy} has the same size ({size} bytes). Only the size is compared: another build of "
                         "that size looks the same. update_card_copy=true replaces it")
        elif not sure:
            lines.append(f"{copy} ({copy_size} bytes) is the app's binary or an asset: metadata.json in its folder "
                         "did not name the executable. Not replaced")
        else:
            lines.append(f"WARNING: {copy} is another build ({copy_size} bytes, this one {size}). The launcher shows "
                         "[Mismatch], and with its reinstall-on-mismatch setting on, a start from its menu copies "
                         "that file over this install. app_start is not affected. Install again with "
                         f"update_card_copy=true (your claim must name {os.path.dirname(copy)} in sd_folders), or "
                         "ask the human to remove the copy.")
    return "\n".join(lines)


def t_verify(args):
    path = host_path(args, args["file"])
    slug = plain("slug", args["slug"])
    if not os.path.isfile(path):
        raise Refused(f"no file {path}")
    size = os.path.getsize(path)
    lines = [f"{path}: {size} bytes"]
    in_appfs = any(r and r[0] == slug for r in table_rows(badgelink(args, "appfs", "list", guard=anyone)))
    if in_appfs:
        lines.append(appfs_matches(args, slug, path, anyone))
    else:
        lines.append(f"{slug} is NOT in AppFS (appfs_list): app_start cannot start it. A start from the launcher's "
                     "menu first copies the card's binary into AppFS, if there is one and it fits")
    for copy, copy_size, sure in card_copies(args, slug, anyone):
        if copy_size == size:
            lines.append(f"{copy}: {copy_size} bytes, the same size as the file (only the size is compared)")
        elif not sure:
            lines.append(f"{copy}: {copy_size} bytes, the app's binary or an asset: metadata.json in its folder "
                         "did not name the executable")
        elif in_appfs:
            lines.append(f"{copy}: {copy_size} bytes, ANOTHER build: the launcher can copy it over AppFS "
                         "(appfs_install, update_card_copy)")
        else:
            lines.append(f"{copy}: {copy_size} bytes, ANOTHER build: the one the launcher would install")
    return "\n".join(lines)


def t_start(args):
    words = ["start", plain("slug", args["slug"])] + ([plain("arg", args["arg"])] if args.get("arg") else [])
    need_claim()
    out = badgelink(args, *words, timeout=60, guard=need_claim)
    return f"started {args['slug']}. The badge leaves BadgeLink mode; the next badgelink call needs the launcher.\n{out[-500:]}"


def badge_path(path):
    path = "/" + os.path.normpath(str(path)).strip("/")
    return path


def t_fs_list(args):
    path = plain("path", badge_path(args.get("path") or "/sd"))
    listing = badgelink(args, "fs", "list", path, timeout=60, guard=anyone)
    if not args.get("sizes"):
        return listing
    files = [r[1] for r in table_rows(listing) if len(r) == 2 and r[0] == "file"]
    lines = [listing, "", "sizes in bytes:"]
    for name in files[:40]:
        size = stat_size(args, name if name.startswith("/") else f"{path}/{name}", anyone)
        lines.append(f"{'?' if size is None else size:>10}  {name}")
    if len(files) > 40:
        lines.append(f"(the first 40 of {len(files)} files; fs_stat for one of the others)")
    return "\n".join(lines)


def t_fs_stat(args):
    return badgelink(args, "fs", "stat", plain("path", badge_path(args["path"])), timeout=30, guard=anyone)


def t_fs_download(args):
    src = plain("badge_file", badge_path(args["badge_file"]))
    dest = host_path(args, args["host_file"])
    if os.path.exists(dest) and not args.get("overwrite"):
        raise Refused(f"{dest} exists; give overwrite=true to replace it")
    folder = os.path.dirname(dest)
    if not os.path.isdir(folder):
        raise Refused(f"no folder {folder}")
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".download-")
    os.close(fd)
    try:
        badgelink(args, "fs", "download", src, tmp, timeout=1800)
        os.replace(tmp, dest)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.remove(tmp)
    return f"{src} -> {dest} ({os.path.getsize(dest)} bytes)"


def upload_guard(target, seconds):
    """Who may write `target`: anyone on /int while no other session holds the badge; on /sd the
    holder of a claim that names the folder."""
    low = target.lower()
    if low == "/int" or low.startswith("/int/"):
        return not_held_by_other
    if not low.startswith("/sd/"):
        raise Refused(f"{target}: write under /int (free) or under your own /sd folder")

    def guard():
        claim = need_claim(seconds)
        folders = claim.get("sd_folders") or []
        if not any(low.startswith(f + "/") for f in folders):
            raise Refused(f"{target} is outside the SD folders of your claim ({', '.join(folders) or 'none'}). "
                          "The SD card holds every port's data: claim again with sd_folders naming your own "
                          "folder (/sd/<game>, /sd/apps/<slug>). /int is free to write.")
    return guard


def t_fs_upload(args):
    target = plain("badge_file", badge_path(args["badge_file"]))
    host = host_path(args, args["host_file"])
    if not os.path.isfile(host):
        raise Refused(f"no file {host}")
    seconds = os.path.getsize(host) / UPLOAD_BYTES_PER_S + 30
    guard = upload_guard(target, seconds)
    guard()
    out = badgelink(args, "fs", "upload", target, host, timeout=seconds * 3, guard=guard)
    return f"{host} -> {target} ({os.path.getsize(host)} bytes); check the size on the card\n{out[-300:]}"


def t_fs_mkdir(args):
    target = plain("path", badge_path(args["path"])).rstrip("/")
    guard = upload_guard(target + "/", 30)
    guard()
    try:
        badgelink(args, "fs", "mkdir", target, timeout=30, guard=guard)
    except Refused as failed:
        # badgelink fails on a folder that exists: that is fine here
        try:
            badgelink(args, "fs", "stat", target, timeout=30, guard=guard)
        except Refused:
            raise failed from None
        return f"{target} is there already"
    return f"made {target}"


def share_p4port(args):
    """Keep the P4's learned USB port in step between this project and the machine.

    p4port.sh stores what it learns in the project's build/. The badge sits on one
    USB port of this machine, so a project that never learned it takes the copy of
    one that did, and the newest learning wins. Without this a new project's first
    console_read, badgelink_mode or badge_recover fails until someone runs
    console_find in BadgeLink mode (seen 2026-12-13, tanmatsu-OpenDUNE)."""
    build = os.path.join(project_dir(args), "build")

    def age(folder):
        try:
            return os.path.getmtime(os.path.join(folder, P4PORT_FILES[0]))
        except OSError:
            return None

    mine, shared = age(build), age(P4PORT_SHARED)
    if shared is not None and (mine is None or shared > mine):
        src, dst = P4PORT_SHARED, build
    elif mine is not None and (shared is None or mine > shared):
        src, dst = build, P4PORT_SHARED
    else:
        return
    try:
        os.makedirs(dst, exist_ok=True)
        for name in P4PORT_FILES[::-1]:  # the port file last: it is the one whose age decides
            try:
                with open(os.path.join(src, name), "rb") as f:
                    data = f.read()
            except OSError:
                continue
            tmp = os.path.join(dst, name + ".tmp")
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, os.path.join(dst, name))
        stamp = os.path.getmtime(os.path.join(src, P4PORT_FILES[0]))
        os.utime(os.path.join(dst, P4PORT_FILES[0]), (stamp, stamp))
    except OSError:
        pass  # a read-only project or state folder: the script reports what it misses


def script_env(args):
    share_p4port(args)
    return dict(os.environ, P4PORT_DIR=os.path.join(project_dir(args), "build"))


def p4port(args, *words):
    return run_group([os.path.join(SCRIPTS, "p4port.sh"), *words], 30, env=script_env(args), cwd=project_dir(args))


def t_console_find(args):
    if usb_mode() == "badgelink":
        code, out = p4port(args, "--learn")
        if code:
            raise Refused(f"p4port.sh --learn failed: {out}")
        share_p4port(args)
        return ("learned the P4's USB port (BadgeLink mode), stored in the project's build/ and for "
                "every other project on this machine. Start an app, then call console_find again for its tty.")
    code, out = p4port(args)
    if code:
        raise Refused(f"p4port.sh found no P4 console: {out}. Learn the port first: call console_find "
                      "while the badge is in BadgeLink mode")
    return out


def t_console_read(args):
    if args.get("send"):
        send = plain("send", args["send"])
        need_claim()
    else:
        send = None
        not_held_by_other()
    try:
        seconds = max(1.0, min(float(args.get("seconds") or 10), 300.0))
    except (TypeError, ValueError):
        raise Refused("seconds must be a number from 1 to 300")
    patterns = []
    for name in ("until", "grep"):
        pattern = args.get(name)
        if pattern:
            if not isinstance(pattern, str) or len(pattern) > 200:
                raise Refused(f"{name} must be a regular expression of at most 200 characters")
            try:
                re.compile(pattern)
            except re.error as e:
                raise Refused(f"{name} is not a regular expression: {e}")
            patterns.append(f"--{name}={pattern}")
    cmd = [sys.executable, os.path.join(SCRIPTS, "p4console.py"), "--seconds", str(seconds), *patterns]
    if send:
        cmd += ["--send", send]
    # Right after app_start the P4's console port is gone for some seconds:
    # the chip starts again and the tty comes back. Wait for it, do not fail.
    for attempt in range(6):
        code, out = run_group(cmd, seconds + 30, env=script_env(args), cwd=project_dir(args))
        if not (code and "no tty on the P4's port" in out) or attempt == 5:
            break
        time.sleep(2)
    if code and not (code == 4 and args.get("until")):
        raise Refused(f"p4console.py failed ({code}): {out[-1500:]}")
    return out[-20000:] or "(nothing printed)"


def to_badgelink(args, tries=5):
    """Ask the launcher for BadgeLink mode until the USB id says so. Returns what happened."""
    said = ""
    for n in range(1, tries + 1):
        if not wait_usb("present", 15):
            raise Refused("no badge on USB")
        if usb_mode() == "badgelink":
            return "in BadgeLink mode" + (f" after {n - 1} BADGELINK" if n > 1 else " already")
        cmd = [sys.executable, os.path.join(SCRIPTS, "p4console.py"), "--seconds", "3", "--send", "BADGELINK"]
        _, said = run_group(cmd, 40, env=script_env(args), cwd=project_dir(args))
        if "not identified" in said:
            raise Refused(f"{said[-300:]}. Learn the P4's port first: console_find while in BadgeLink mode")
        if wait_usb("badgelink", 8):
            return f"in BadgeLink mode after {n} BADGELINK"
    raise Refused(f"not in BadgeLink mode after {tries} BADGELINK (USB: {usb_mode()}). The launcher answers on its "
                  f"home screen only; an app does not. The console said: {said[-600:] or '(nothing)'}. If an app "
                  "hangs: badge_recover")


def t_badgelink_mode(args):
    need_claim()
    return to_badgelink(args)


def elf_function(path, name):
    """Address and code (at least 16 bytes, at most 256) of a function in a 32-bit little-endian ELF."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:6] != b"\x7fELF\x01\x01":
        raise Refused(f"{path} is not a 32-bit little-endian ELF")
    phoff, shoff = struct.unpack_from("<II", d, 28)
    phentsize, phnum, shentsize, shnum = struct.unpack_from("<HHHH", d, 42)
    sections = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
    want = name.encode() + b"\0"
    for sh in sections:
        if sh[1] != 2 or sh[6] >= shnum:  # SHT_SYMTAB; sh_link is its string table
            continue
        strings = sections[sh[6]][4]
        for off in range(sh[4], sh[4] + sh[5] - 15, 16):
            st_name, value, size, info = struct.unpack_from("<IIIB", d, off)
            if info & 15 == 2 and d[strings + st_name:strings + st_name + len(want)] == want:
                for i in range(phnum):
                    p_type, p_offset, vaddr, _, filesz = struct.unpack_from("<5I", d, phoff + i * phentsize)
                    if p_type == 1 and vaddr <= value and value + 16 <= vaddr + filesz:
                        at = p_offset + value - vaddr
                        return value, d[at:at + min(max(size, 16), 256, vaddr + filesz - value)]
                raise Refused(f"{name} at 0x{value:08x} is in no loaded part of {path}")
    raise Refused(f"no function {name} in {path}: give the ELF of the build that runs, not a stripped one")


def find_elf(args):
    if args.get("elf"):
        path = host_path(args, args["elf"])
        if not os.path.isfile(path):
            raise Refused(f"no file {path}")
        return path
    found = sorted(glob.glob(os.path.join(project_dir(args), "build", "*", "*.elf")))
    if len(found) != 1:
        raise Refused("give `elf`, the ELF of the build that runs on the badge: found "
                      + (", ".join(found) or f"none under {project_dir(args)}/build/*/"))
    return found[0]


def jal_offset(word):
    """The jump distance in a RISC-V `jal`."""
    offset = (word >> 31) << 20 | (word >> 12 & 0xff) << 12 | (word >> 20 & 1) << 11 | (word >> 21 & 0x3ff) << 1
    return offset - (1 << 21) if offset & 1 << 20 else offset


def rv_pattern(code):
    """What stays the same in a RISC-V function when a rebuild moves it: (mask, [(place, jal distance)]).

    A `jal` keeps only its opcode and register, and so does `auipc` or `lui` with the instruction after it,
    which holds the other half of an address; the compressed jumps and `c.lui` keep their opcode. All else is
    code that reads the same at every address.
    """
    mask, jumps, half_address, at = bytearray(b"\xff" * len(code)), [], False, 0
    while at + 2 <= len(code):
        first = code[at] | code[at + 1] << 8
        size = 4 if first & 3 == 3 else 2
        if at + size > len(code):
            break
        keep, after = None, False
        if size == 4:
            word = int.from_bytes(code[at:at + 4], "little")
            if word & 0x7f == 0x6f:
                keep = b"\xff\x0f\0\0"
                jumps.append((at, jal_offset(word)))
            elif word & 0x7f in (0x17, 0x37):
                keep, after = b"\xff\x0f\0\0", True
            elif half_address:
                keep = b"\x7f\0\0\0"
        elif first & 3 == 1 and first >> 13 in (1, 5):  # c.jal, c.j
            keep = b"\x03\xe0"
        elif first & 3 == 1 and first >> 13 == 3 and first >> 7 & 31 != 2:  # c.lui
            keep, after = b"\x83\xef", True
        elif half_address:
            keep = b"\x03\xe0"
        if keep:
            mask[at:at + size] = keep
        half_address, at = after, at + size
    mask[at:] = bytes(len(code) - at)
    return bytes(mask), jumps


def find_moved(memory, start, address, code):
    """Where the function `code` (at `address` in the ELF) is in `memory`, read from `start` on the badge: the
    address, or None and why not. The fixed code must be there once, and every `jal` in it must go where the
    ELF's goes: to the same address (what it calls did not move) or as far off as the function itself."""
    mask, jumps = rv_pattern(code)
    if sum(m == 0xff for m in mask) < 8:
        return None, "the function has too little code that is the same at every address"
    found = []
    for place in range(0, len(memory) - len(code) + 1, 2):
        if any((memory[place + n] ^ code[n]) & mask[n] for n in range(len(code))):
            continue
        moved = start + place - address
        distances = [jal_offset(int.from_bytes(memory[place + at:place + at + 4], "little")) for at, _ in jumps]
        if all(moved + here - there in (0, moved) for here, (_, there) in zip(distances, jumps)):
            found.append(start + place)
    if len(found) != 1:
        return None, (f"the function is there {len(found)} times" if found else "the function is not there")
    return found[0], ""


def jtag(args, tcl):
    cmd = [os.path.join(SCRIPTS, "p4jtag.sh")]
    for line in tcl:
        cmd += ["-c", line]
    return run_group(cmd, 60, env=script_env(args), cwd=project_dir(args))[1]


def t_recover(args):
    need_claim(120)
    mode = usb_mode()
    if mode != "debug":
        raise Refused(f"USB: {mode}. badge_recover is for an app that hangs (debug mode)"
                      + (": the launcher runs, there is nothing to recover" if mode == "badgelink" else ""))
    if args.get("rom_reset"):
        return rom_reset(args)
    elf = find_elf(args)
    address, function = elf_function(elf, RESTART)
    resume = ["resume", "targets esp32p4.hp.cpu1", "catch {resume}", "shutdown"]

    def send(to, code):
        # Both cores halt; the code at the address must be the code given, or nothing is written; cpu0 then
        # continues in the function that restarts into the launcher.
        return jtag(args, ["init", "halt", "targets esp32p4.hp.cpu0",
                           f"set got [read_memory 0x{to:08x} 8 16]",
                           "set same 1",
                           "foreach a $got b {%s} { if {$a != $b} { set same 0 } }" % " ".join(str(b) for b in code),
                           "if {$same} { reg pc 0x%08x; echo {RECOVER: pc set} } else "
                           "{ echo \"RECOVER: other code: $got\" }" % to] + resume)

    out = send(address, function[:16])
    moved = ""
    if "RECOVER: other code" in out:
        # A build of the same app from before or after this ELF runs (a rebuild since the install is the
        # usual case): the function is the same code some bytes away. Read both sides and look for it.
        start = (address - RECOVER_REACH) & ~1
        seen = jtag(args, ["init", "halt", "targets esp32p4.hp.cpu0",
                           f"echo \"RECOVER memory: [read_memory 0x{start:08x} 8 {RECOVER_REACH}] "
                           f"[read_memory 0x{start + RECOVER_REACH:08x} 8 {RECOVER_REACH}]\""] + resume)
        found = re.search(r"RECOVER memory: ((?:0x[0-9a-fA-F]+\s*)+)", seen)
        memory = bytes(int(b, 16) for b in found.group(1).split()) if found else b""
        at, why = find_moved(memory, start, address, function) if memory else (None, "its code could not be read")
        if at is None:
            raise Refused(f"not recovered: the code on the badge at 0x{address:08x} is not this ELF's, and within "
                          f"{RECOVER_REACH} bytes {why}: another app or another BSP runs. Nothing was written and "
                          f"the app was resumed. Give the ELF of the build that runs.\n{out[-600:]}")
        out = send(at, memory[at - start:at - start + 16])
        moved = (f"; an older or newer build than this ELF runs, the function was found "
                 f"{abs(at - address)} bytes {'lower' if at < address else 'higher'} by its code")
        address = at
    if "RECOVER: pc set" not in out:
        raise Refused(f"not recovered: OpenOCD did not get that far.\n{out[-1500:]}")
    head = f"cpu0 sent to {RESTART} (0x{address:08x}, {os.path.basename(elf)}{moved})"
    time.sleep(2)  # the restart takes the USB device away for a moment
    if args.get("stay_debug"):
        return f"{head}. USB: {usb_mode()}"
    try:
        return f"{head}; {to_badgelink(args)}"
    except Refused as e:
        raise Refused(f"{head}, but the launcher did not answer: {e}\nThe app's own code may be unusable (a stack "
                      "pointer outside RAM, code in RAM overwritten). Try badge_recover with rom_reset=true: it "
                      "needs no ELF and none of the app's code")


def rom_reset(args):
    """The last resort, for an app whose own code cannot run: do by hand what bsp_device_restart_to_launcher does
    (clear the launcher's start selection in the RTC retain memory), give cpu0 a stack in the ROM's RAM and send
    it to the ROM's software_reset. On the badge, 2026-12-15: an app whose stack pointer had run below RAM, with
    its code in RAM overwritten; the launcher was back in seconds."""
    out = jtag(args, ["init", "halt", "targets esp32p4.hp.cpu1",
                      "echo \"RECOVER seen cpu1: [reg pc] [reg sp]\"",
                      "targets esp32p4.hp.cpu0",
                      "echo \"RECOVER seen cpu0: [reg pc] [reg sp] [reg ra] [reg mepc] [reg mcause]\"",
                      f"echo \"RECOVER seen selection: [read_memory 0x{RETAIN_CUSTOM:08x} 32 2]\"",
                      f"write_memory 0x{RETAIN_CUSTOM:08x} 32 {{0 0}}",
                      f"reg sp 0x{ROM_STACK:08x}", f"reg pc 0x{ROM_RESET:08x}", "echo {RECOVER: rom reset}",
                      "resume", "targets esp32p4.hp.cpu1", "catch {resume}", "shutdown"])
    if "RECOVER: rom reset" not in out:
        raise Refused(f"not recovered: OpenOCD did not get that far.\n{out[-1500:]}")
    seen = "\n".join(line.replace("RECOVER seen ", "  ") for line in out.splitlines() if "RECOVER seen" in line)
    head = (f"start selection cleared (8 bytes at 0x{RETAIN_CUSTOM:08x}), cpu0 sent to the ROM's software_reset "
            f"(0x{ROM_RESET:08x}). Before that:\n{seen}\nKeep these lines: they say where the app hung.\n"
            "The next app_start may come back to the launcher instead of the app (seen twice in two): start it again")
    time.sleep(5)  # the chip restarts and the launcher boots
    if args.get("stay_debug"):
        return f"{head}\nUSB: {usb_mode()}"
    return f"{head}\n{to_badgelink(args)}"


def number(args, name, default, low, high):
    value = args.get(name)
    try:
        value = float(default if value is None else value)
    except (TypeError, ValueError):
        value = None
    if value is None or not low <= value <= high:
        raise Refused(f"{name} must be a number from {low} to {high}")
    return value


def camera(args):
    """The V4L2 device that looks at the badge: the `device` argument, TANMATSU_CAMERA, or the first
    real camera. TANMATSU_CAMERA=off switches the tool off."""
    device = args.get("device") or os.environ.get("TANMATSU_CAMERA")
    if device:
        device = str(device)
        if device.lower() == "off":
            raise Refused("the camera is switched off for this server (TANMATSU_CAMERA=off)")
        if not re.fullmatch(r"/dev/video\d+", device):
            raise Refused("device must be /dev/video<N>")
        return device
    nodes = sorted(glob.glob(os.path.join(VIDEO_SYS, "video*")), key=lambda n: int(re.sub(r"\D", "", n[-4:]) or 0))
    for node in nodes:
        with contextlib.suppress(OSError, ValueError):
            first = int(open(os.path.join(node, "index")).read()) == 0
            if first and "/virtual/" not in os.path.realpath(node) + "/":
                return "/dev/" + os.path.basename(node)
    raise Refused("no camera found: connect one, or name it with device or TANMATSU_CAMERA")


def media_file(prefix):
    """A new file name stem in MEDIA; all but the newest 40 files there are removed."""
    os.makedirs(MEDIA, exist_ok=True)
    for path in sorted(glob.glob(os.path.join(MEDIA, "*")), key=os.path.getmtime)[:-40]:
        with contextlib.suppress(OSError):
            os.remove(path)
    return os.path.join(MEDIA, f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}")


def t_look(args):
    frames = int(number(args, "frames", 1, 1, 6))
    interval = number(args, "interval", 1.0, 0.2, 10)
    device = camera(args)
    stem = media_file("look")
    # The first 1.5 s are for the camera's exposure control.
    pick = ["-ss", "1.5"] + (["-vf", f"fps={1 / interval:g}"] if frames > 1 else [])
    exposure = None if args.get("exposure") is None else int(number(args, "exposure", 0, 1, 10000))
    out = ""
    with locked(CAMERA_LOCK, wait=90, what="the camera"):
        auto = None
        if exposure is not None:
            # A fixed exposure time, and the camera's own mode back after the picture.
            try:
                _, was = run_group([V4L2CTL, "-d", device, "-C", "auto_exposure"], 10)
                auto = (re.search(r"auto_exposure:\s*(\d+)", was) or [None, "3"])[1]
                code, out = run_group([V4L2CTL, "-d", device,
                                       f"--set-ctrl=auto_exposure=1,exposure_time_absolute={exposure}"], 10)
            except OSError as e:
                raise Refused(f"exposure needs v4l2-ctl (v4l-utils): {e}")
            if code:
                run_group([V4L2CTL, "-d", device, f"--set-ctrl=auto_exposure={auto}"], 10)
                raise Refused(f"{device} did not take exposure {exposure}: {out[-300:]}. Its range: "
                              "v4l2-ctl -d <device> -l")
        try:
            for mode in (["-input_format", "mjpeg", "-video_size", "1280x720"], []):
                code, out = run_group([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "v4l2", *mode, "-i",
                                       device, *pick, "-frames:v", str(frames), "-q:v", "4", "-y",
                                       stem + "-%d.jpg"], 30 + frames * interval)
                if code == 0:
                    break
        finally:
            if auto is not None:
                run_group([V4L2CTL, "-d", device, f"--set-ctrl=auto_exposure={auto}"], 10)
    files = sorted(f for f in glob.glob(stem + "-*.jpg") if 0 < os.path.getsize(f) < 4 << 20)
    if code or not files:
        raise Refused(f"no picture from {device}: {out[-400:] or 'no frame was written'}. Another program can hold "
                      "the camera")
    text = (f"{len(files)} picture(s) from {device}" + (f", {interval:g} s apart" if len(files) > 1 else "") +
            (f", exposure {exposure}" if exposure is not None else "") +
            ":\n" + "\n".join(files) + "\nA photograph of the panel: judge what is shown and whether it moves, not "
            "exact colours or brightness. The camera sees the room too.")
    blocks = [{"type": "text", "text": text}]
    for path in files:
        with open(path, "rb") as f:
            blocks.append({"type": "image", "data": base64.b64encode(f.read()).decode(), "mimeType": "image/jpeg"})
    return blocks


def spectrum_peak(samples, rate):
    """The strongest frequency above 100 Hz in `samples` (a power of two of them), in Hz."""
    n = len(samples)

    def fft(x):
        if len(x) == 1:
            return x
        even, odd = fft(x[0::2]), fft(x[1::2])
        half = len(x) // 2
        turned = [cmath.exp(-2j * math.pi * k / len(x)) * odd[k] for k in range(half)]
        return [even[k] + turned[k] for k in range(half)] + [even[k] - turned[k] for k in range(half)]

    spectrum = fft([complex(v * (0.5 - 0.5 * math.cos(2 * math.pi * i / n))) for i, v in enumerate(samples)])
    low = int(100 * n / rate) + 1
    best = max(range(low, n // 2), key=lambda k: abs(spectrum[k]))
    return best * rate / n


def sound_levels(path):
    """One line per second of a mono 16-bit WAV, without its first second: level and strongest frequency."""
    with wave.open(path) as w:
        rate, count = w.getframerate(), w.getnframes()
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise Refused(f"{path}: not a mono 16-bit recording")
        samples = struct.unpack(f"<{count}h", w.readframes(count))
    rows = []
    for start in range(rate, count - rate // 2, rate):
        chunk = samples[start:start + rate]
        mean = sum(chunk) / len(chunk)  # this microphone has a large DC offset
        chunk = [v - mean for v in chunk]
        rms = math.sqrt(sum(v * v for v in chunk) / len(chunk))
        level = 20 * math.log10(max(rms, 1.0) / 32768)
        rows.append((level, spectrum_peak(chunk[:4096], rate) if len(chunk) >= 4096 else 0.0))
    return rows


def t_listen(args):
    seconds = int(number(args, "seconds", 5, 1, 30))
    source = os.environ.get("TANMATSU_MIC") or "default"
    if source.lower() == "off":
        raise Refused("the microphone is switched off for this server (TANMATSU_MIC=off)")
    path = media_file("listen") + ".wav"
    with locked(MIC_LOCK, wait=90, what="the microphone"):
        code, out = run_group([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "pulse", "-i", source, "-t",
                               str(seconds + 1), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-y", path],
                              seconds + 30)
    if code or not os.path.isfile(path):
        raise Refused(f"no recording: {out[-400:] or 'no file was written'}")
    rows = sound_levels(path)
    if not rows:
        raise Refused(f"{path}: too short to measure")
    lines = [f"{len(rows)} s from the microphone ({source}): {path}"]
    lines += [f"  second {i + 1}: {level:6.1f} dBFS, strongest {peak:.0f} Hz" for i, (level, peak) in enumerate(rows)]
    levels = [level for level, _ in rows]
    lines.append(f"loudest {max(levels):.1f} dBFS, quietest {min(levels):.1f} dBFS. The microphone hears the room, "
                 "not only the badge: compare with a recording made while the app is silent.")
    return "\n".join(lines)


HOLDER = {"type": "string", "description": "your session's name, for the other sessions to read. Keep one name: "
                                           "a claim of this session under another name is refused, so that "
                                           "sub-agents of one session do not take each other's claim"}
PROJECT = {"type": "string", "description": "the app's project folder (default: this session's); "
                                            "relative host paths start here"}
TOOLS = {
    "badge_status": (t_status, "Is a Tanmatsu on USB, in which mode (badgelink, debug, absent), who holds it, which ttys exist.",
                     {}, []),
    "badge_claim": (t_claim, "Claim the shared badge before uploading, starting or playtesting. Fails while another "
                    "session holds it. Claim again to extend or to change the SD folders. The claim belongs to "
                    "this session.",
                    {"holder": HOLDER, "purpose": {"type": "string", "description": "what you will do, for the others"},
                     "minutes": {"type": "integer", "description": "how long, 1 to 120 (default 15)"},
                     "wait_seconds": {"type": "number", "description": "wait this long for another session to "
                                                                        "release it, at most 600 (default 0). The sessions that "
                                                                        "wait get it in the order they asked; when "
                                                                        "the wait runs out, claim again within 3 min "
                                                                        "and you keep your place"},
                     "sd_folders": {"type": "array", "items": {"type": "string"},
                                    "description": "your own folders on the SD card that you may write, "
                                                   "e.g. /sd/<game>, /sd/apps/<slug>"}},
                    ["holder", "purpose"]),
    "badge_release": (t_release, "Release your claim when done.", {}, []),
    "badge_look": (t_look, "Photograph the badge with the host's camera and return the picture(s): see what a build "
                   "shows with nobody at the badge. Several frames show whether the picture moves. Needs no claim. "
                   "The camera sees whatever is in front of it, the room too; if the badge is not in the picture, "
                   "ask the human to aim the camera.",
                   {"frames": {"type": "integer", "description": "how many pictures, 1 to 6 (default 1)"},
                    "interval": {"type": "number", "description": "seconds between them, 0.2 to 10 (default 1)"},
                    "exposure": {"type": "integer",
                                 "description": "a fixed exposure time, in the camera's units, for this picture "
                                                "only. Give it when the panel comes out white in a dark room: "
                                                "automatic exposure sets itself to the dark around the badge. "
                                                "Try 140; lower is darker"},
                    "device": {"type": "string", "description": "/dev/video<N> (default: the first real camera)"}},
                   []),
    "badge_listen": (t_listen, "Record the host's microphone and return the level and the strongest frequency for "
                     "each second: tell sound from silence, and a tone from noise, with nobody at the badge. Needs "
                     "no claim. The microphone hears the room: measure once with the app silent to compare.",
                     {"seconds": {"type": "integer", "description": "how long, 1 to 30 (default 5)"}}, []),
    "badgelink_mode": (t_badgelink_mode, "Bring the badge from the launcher in debug mode to BadgeLink mode: sends "
                       "BADGELINK on the console and waits for the USB id, up to five times. Use it after a run "
                       "that left for the launcher. Needs your claim.", {"project_dir": PROJECT}, []),
    "badge_recover": (t_recover, "Send an app that hangs to the launcher over JTAG, with nobody at the badge, then "
                      "to BadgeLink mode. Halts the P4, checks that the code at bsp_device_restart_to_launcher is "
                      "the ELF's, sets cpu0's pc to it and resumes. When an older or newer build of the same app "
                      "runs (a rebuild since the install), it looks for the function's code within 8 KB and "
                      "checks where its calls go. Writes one register, never the flash. Needs your claim, debug "
                      "mode, OpenOCD (ESP-IDF's tools) and an ELF of the app that runs. When that does not bring "
                      "the launcher back, or there is no ELF: rom_reset.",
                      {"elf": {"type": "string", "description": "the app's ELF, best the running build's "
                                                                "(default: the one ELF under the project's "
                                                                "build/*/)"},
                       "stay_debug": {"type": "boolean", "description": "do not ask for BadgeLink mode after"},
                       "rom_reset": {"type": "boolean",
                                     "description": "the last resort, with no ELF and none of the app's code: clear "
                                                    "the launcher's start selection in RTC memory (8 bytes), give "
                                                    "cpu0 a stack and send it to the ROM's software_reset. For an "
                                                    "app that boot-loops or whose stack or code is gone. Returns "
                                                    "where both cores were"},
                       "project_dir": PROJECT}, []),
    "appfs_list": (t_appfs_list, "AppFS room and the installed apps (badgelink). Works under another session's "
                   "claim too.", {"project_dir": PROJECT}, []),
    "appfs_install": (t_install, "Upload an app to AppFS over badgelink, after checking that it fits: an upload "
                      "without room would delete the old copy first. Says how old the file is, and warns when "
                      "/sd/apps/<slug> or /int/apps/<slug> holds another build, which the launcher can copy over "
                      "the install. Needs your claim. Never flashes.",
                      {"file": {"type": "string", "description": "the app's .bin"},
                       "slug": {"type": "string"}, "title": {"type": "string"},
                       "version": {"type": "integer", "description": "revision number"},
                       "update_card_copy": {"type": "boolean",
                                            "description": "also replace the copy of the app in "
                                                           "/sd/apps/<slug> (name that folder in your claim's "
                                                           "sd_folders) or /int/apps/<slug>"},
                       "project_dir": PROJECT},
                      ["file", "slug"]),
    "appfs_verify": (t_verify, "Is the app on the badge this file? Compares the CRC-32 of the AppFS copy with the "
                     "file's, and the sizes of the copies in /sd/apps/<slug> and /int/apps/<slug>. Run it before "
                     "a measuring series. Reads only; works under another session's claim too.",
                     {"file": {"type": "string", "description": "the app's .bin"}, "slug": {"type": "string"},
                      "project_dir": PROJECT}, ["file", "slug"]),
    "app_start": (t_start, "Start an installed app by slug. Needs your claim.",
                  {"slug": {"type": "string"}, "arg": {"type": "string"}, "project_dir": PROJECT}, ["slug"]),
    "fs_list": (t_fs_list, "List a folder on the badge (default /sd). `sizes` adds the size of each file (one "
                "more badgelink call per file, the first 40). Works under another session's claim too.",
                {"path": {"type": "string"}, "sizes": {"type": "boolean"}, "project_dir": PROJECT}, []),
    "fs_stat": (t_fs_stat, "Type, size and times of one file or folder on the badge. Works under another "
                "session's claim too.", {"path": {"type": "string"}, "project_dir": PROJECT}, ["path"]),
    "fs_download": (t_fs_download, "Copy a file from the badge (an SD log, a crash record) to this machine. "
                    "Refuses to replace an existing file unless overwrite is true.",
                    {"badge_file": {"type": "string"}, "host_file": {"type": "string"},
                     "overwrite": {"type": "boolean"}, "project_dir": PROJECT}, ["badge_file", "host_file"]),
    "fs_upload": (t_fs_upload, "Copy a file to the badge. /int (internal FAT) is a playground: no claim needed. "
                  "/sd is guarded: needs your claim with that folder in sd_folders. Slow (about 70 KB/s): big "
                  "game data goes by card reader.",
                  {"badge_file": {"type": "string"}, "host_file": {"type": "string"}, "project_dir": PROJECT},
                  ["badge_file", "host_file"]),
    "fs_mkdir": (t_fs_mkdir, "Make a folder on the badge, before the first fs_upload into it (an upload into a "
                 "missing folder fails with \"Requested file/resource not found\"). Same rule as fs_upload: "
                 "/int is free, /sd needs your claim with that folder in sd_folders.",
                 {"path": {"type": "string"}, "project_dir": PROJECT}, ["path"]),
    "console_find": (t_console_find, "Find the P4's console tty (p4port.sh). In BadgeLink mode it learns the P4's "
                     "USB port; while an app runs it prints the tty. Opens no port.",
                     {"project_dir": PROJECT}, []),
    "console_read": (t_console_read, "Read the P4's console without resetting the chip (p4console.py), for `seconds` "
                     "(default 10, at most 300). `until` stops at the first line matching a regular expression, "
                     "to watch a run to its end; `grep` returns only matching lines. `send` writes one line "
                     "first and needs your claim. For BadgeLink mode use badgelink_mode: it retries.",
                     {"seconds": {"type": "number"}, "send": {"type": "string"},
                      "until": {"type": "string", "description": "regular expression: stop at the first line that matches"},
                      "grep": {"type": "string", "description": "regular expression: return only matching lines"},
                      "project_dir": PROJECT}, []),
}


# --- MCP over stdio --------------------------------------------------------------

def error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(msg):
    if not isinstance(msg, dict):
        return error(None, -32600, "a request must be a JSON object")
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        asked = (msg.get("params") or {}).get("protocolVersion") if isinstance(msg.get("params"), dict) else None
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}},
            "serverInfo": {"name": "tanmatsu", "version": VERSION},
            "instructions": "Claim the badge (badge_claim) before you upload, start or playtest, and release it "
                            "after. Install with appfs_install, never by flashing. The SD card is guarded: write "
                            "only in your own folders. /int is a playground. After a run: badgelink_mode; "
                            "for an app that hangs: badge_recover. "
                            "badge_look and badge_listen: the host's camera and microphone on the badge."}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {"name": name, "description": desc,
             "inputSchema": {"type": "object", "properties": props, "required": req}}
            for name, (_, desc, props, req) in TOOLS.items()]}}
    if method == "tools/call":
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        tool = TOOLS.get(params.get("name"))
        if not tool:
            return error(mid, -32602, f"no tool {params.get('name')}")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            if params.get("name") in NO_DEVICE:
                text, failed = tool[0](arguments), False
            else:
                with DEVICE:
                    text, failed = tool[0](arguments), False
            if isinstance(text, list):  # content blocks: a text, then pictures
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": text, "isError": False}}
        except Refused as e:
            text, failed = str(e), True
        except KeyError as e:
            text, failed = f"missing argument {e}", True
        except Exception as e:  # a bad argument must not take the server down
            text, failed = f"{type(e).__name__}: {e}", True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": failed}}
    return error(mid, -32601, f"no method {method}")


# A session's sub-agents share this server. A tool call runs in its own thread, so that a long one (an
# upload, a console read) does not hold up another agent's badge_status or badge_claim. The tools that
# talk to the badge still run one at a time: the badge has one USB link.
NO_DEVICE = {"badge_status", "badge_claim", "badge_release", "badge_look", "badge_listen"}
DEVICE = threading.Lock()
WRITE = threading.Lock()


def send(reply):
    if reply is not None:
        with WRITE:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


def main():
    calls = []
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            send(error(None, -32700, "not JSON"))
            continue
        if isinstance(msg, dict) and msg.get("method") == "tools/call" and msg.get("id") is not None:
            call = threading.Thread(target=lambda m=msg: send(handle(m)))
            call.start()
            calls = [c for c in calls if c.is_alive()] + [call]
        else:
            send(handle(msg))
    for call in calls:  # the input ended: let the running calls answer
        call.join()


if __name__ == "__main__":
    main()
