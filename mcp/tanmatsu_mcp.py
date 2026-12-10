#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""MCP server for a Tanmatsu badge on this machine's USB: share it safely.

Several Claude sessions often work on Tanmatsu apps at once, with one badge.
This server gives them:

- a lock (badge_claim / badge_release), kept in a file that every session's
  server reads, so "is the badge free?" has one answer;
- badgelink without collisions: one badgelink command at a time, and none
  while another session holds the badge;
- an AppFS install that checks the room before badgelink deletes the old
  copy, and refuses apps over 50 pages;
- the P4's console, read without a reset, found by the tanmatsu skill's
  p4port.sh;
- the SD card guarded: it holds every port's game data, saves and logs, so
  a write there needs a claim that names the folder. The internal FAT
  (/int) is a playground: writes there need no claim.

It has no flash tool: apps go on the badge over badgelink only. Deleting an
app or a file is left to the human.

Standard library only; badgelink and pyserial come from the badgelink
checkout (its tools/.venv). MCP over stdio, newline-delimited JSON-RPC 2.0.

Environment:
  TANMATSU_BADGELINK    path to badgelink.sh (default: the project's
                        badgelink/tools/badgelink.sh, else the first one with
                        a .venv under ~/Projects/*/badgelink)
  TANMATSU_BADGE_STATE  folder for the lock files
                        (default ~/.local/state/tanmatsu-badge)
  TANMATSU_LSUSB        lsusb command (tests)
"""
import fcntl
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

PROTOCOL = "2025-06-18"
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "tanmatsu", "scripts")
PAGE = 65536
MAX_PAGES = 50
STATE = os.environ.get("TANMATSU_BADGE_STATE") or os.path.expanduser("~/.local/state/tanmatsu-badge")
LOCK_FILE = os.path.join(STATE, "claim.json")
USB_LOCK = os.path.join(STATE, "usb.lock")


class Refused(Exception):
    pass


# --- where things are -------------------------------------------------------

def project_dir(args):
    return os.path.abspath(args.get("project_dir") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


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


def ttys():
    found = {}
    for path in sorted(glob.glob("/dev/serial/by-path/*")):
        found.setdefault(os.path.realpath(path), path)
    for tty in glob.glob("/dev/ttyACM*"):
        found.setdefault(tty, tty)
    return [f"{tty} ({name})" if name != tty else tty for tty, name in sorted(found.items())]


# --- the claim ------------------------------------------------------------------

def read_claim():
    try:
        with open(LOCK_FILE) as f:
            claim = json.load(f)
    except (OSError, ValueError):
        return None
    if claim.get("expires", 0) < time.time():
        return None
    return claim


def write_claim(claim):
    os.makedirs(STATE, exist_ok=True)
    tmp = LOCK_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(claim, f)
    os.replace(tmp, LOCK_FILE)


def claim_text(claim):
    if not claim:
        return "free"
    left = int((claim["expires"] - time.time()) / 60)
    return f"held by {claim['holder']} ({claim['purpose']}), about {left} min left"


def need_claim(args):
    holder = (args.get("holder") or "").strip()
    if not holder:
        raise Refused("give `holder`: your session's name, as in badge_claim")
    claim = read_claim()
    if not claim or claim["holder"] != holder:
        raise Refused(f"claim the badge first (badge_claim); it is {claim_text(claim)}")


def not_held_by_other(args):
    claim = read_claim()
    if claim and claim["holder"] != (args.get("holder") or "").strip():
        raise Refused(f"the badge is {claim_text(claim)}; wait, or ask that session")


# --- running badgelink ------------------------------------------------------------

def badgelink(args, *words, timeout=600):
    if usb_mode() != "badgelink":
        raise Refused(f"the badge is not in BadgeLink mode (USB: {usb_mode()}). Return to the launcher "
                      "home screen and press the purple diamond, or console_send BADGELINK while the "
                      "launcher runs in debug mode")
    os.makedirs(STATE, exist_ok=True)
    with open(USB_LOCK, "w") as lock:
        deadline = time.time() + 60
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() > deadline:
                    raise Refused("another badgelink command has run for over a minute; try again later")
                time.sleep(0.5)
        r = subprocess.run([badgelink_sh(args), *words], capture_output=True, text=True, timeout=timeout)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0:
        raise Refused(f"badgelink {' '.join(words)} failed ({r.returncode}): {out[-2000:]}")
    return out


def appfs_room(args):
    usage = badgelink(args, "appfs", "usage")
    m = re.search(r"Usage:\s*(\d+)K\s*/\s*(\d+)K", usage)
    if not m:
        raise Refused(f"cannot read appfs usage: {usage}")
    used_k, total_k = int(m.group(1)), int(m.group(2))
    return used_k, total_k, badgelink(args, "appfs", "list")


# --- tools --------------------------------------------------------------------

def t_status(args):
    claim = read_claim()
    lines = [f"USB: {usb_mode()}", f"claim: {claim_text(claim)}"]
    tty = ttys()
    if tty:
        lines.append("ttys: " + "; ".join(tty))
        lines.append("Which tty is the P4's: console_find (p4port.sh). The other 303a:1001 may be the ESP32-C6.")
    return "\n".join(lines)


def t_claim(args):
    holder = (args.get("holder") or "").strip()
    purpose = (args.get("purpose") or "").strip()
    if not holder or not purpose:
        raise Refused("give `holder` (your session's name) and `purpose` (what you will do)")
    minutes = max(1, min(int(args.get("minutes") or 15), 120))
    folders = []
    for folder in args.get("sd_folders") or []:
        folder = "/" + os.path.normpath(folder).strip("/")
        if not folder.startswith("/sd/") or folder.count("/") < 2:
            raise Refused(f"sd_folders must be folders under /sd, such as /sd/<game> or /sd/apps/<slug>: {folder}")
        folders.append(folder)
    claim = read_claim()
    if claim and claim["holder"] != holder:
        raise Refused(f"the badge is {claim_text(claim)}")
    write_claim({"holder": holder, "purpose": purpose, "sd_folders": folders,
                 "since": time.time(), "expires": time.time() + 60 * minutes})
    sd = f" SD writes allowed in: {', '.join(folders)}." if folders else " No SD folder named: SD writes refused."
    return f"claimed by {holder} for {minutes} min: {purpose}.{sd} Call badge_release when done."


def t_release(args):
    holder = (args.get("holder") or "").strip()
    claim = read_claim()
    if not claim:
        return "the badge was not claimed"
    if claim["holder"] != holder:
        raise Refused(f"the badge is {claim_text(claim)}, not yours to release")
    os.remove(LOCK_FILE)
    return "released"


def t_appfs_list(args):
    not_held_by_other(args)
    used_k, total_k, listing = appfs_room(args)
    return f"{used_k}K of {total_k}K used, {(total_k - used_k) // 64} pages of 64K free\n{listing}"


def t_install(args):
    need_claim(args)
    path = os.path.abspath(args["file"])
    slug = args["slug"]
    if not os.path.isfile(path):
        raise Refused(f"no file {path}")
    size = os.path.getsize(path)
    need = (size + PAGE - 1) // PAGE
    if need > MAX_PAGES:
        raise Refused(f"{size} bytes is {need} pages; the bootloader starts at most {MAX_PAGES}")
    used_k, total_k, listing = appfs_room(args)
    free = (total_k - used_k) // 64
    old = 0
    for line in listing.splitlines():
        words = line.split()
        if words and words[0] == slug and words[-1].rstrip("K").isdigit():
            old = (int(words[-1].rstrip("K")) + 63) // 64
    if need > free + old:
        raise Refused(f"{need} pages needed, {free} free plus {old} of the old {slug}: {need - free - old} short. "
                      "Nothing was deleted. Ask the human which app may go (appfs_list), and tell the other sessions")
    out = badgelink(args, "appfs", "upload", slug, args.get("title") or slug, str(args.get("version") or 1), path)
    return f"installed {slug}: {size} bytes, {need} pages; {free + old - need} pages left\n{out[-500:]}"


def t_start(args):
    need_claim(args)
    words = ["start", args["slug"]] + ([args["arg"]] if args.get("arg") else [])
    out = badgelink(args, *words)
    return f"started {args['slug']}. The badge leaves BadgeLink mode; the next badgelink call needs the launcher.\n{out[-500:]}"


def t_fs_list(args):
    not_held_by_other(args)
    return badgelink(args, "fs", "list", args.get("path") or "/sd")


def t_fs_download(args):
    not_held_by_other(args)
    host = os.path.abspath(args["host_file"])
    badgelink(args, "fs", "download", args["badge_file"], host)
    return f"{args['badge_file']} -> {host} ({os.path.getsize(host)} bytes)"


def badge_path(path):
    path = "/" + os.path.normpath(path).strip("/")
    if path.startswith("//"):
        path = path[1:]
    return path


def t_fs_upload(args):
    target = badge_path(args["badge_file"])
    if target == "/int" or target.startswith("/int/"):
        not_held_by_other(args)
    elif target.startswith("/sd/"):
        need_claim(args)
        folders = read_claim().get("sd_folders") or []
        if not any(target.startswith(f + "/") for f in folders):
            raise Refused(f"{target} is outside the SD folders of your claim ({', '.join(folders) or 'none'}). "
                          "The SD card holds every port's data: claim again with sd_folders naming your own "
                          "folder (/sd/<game>, /sd/apps/<slug>). /int is free to write.")
    else:
        raise Refused(f"{target}: write under /int (free) or under your own /sd folder")
    args = dict(args, badge_file=target)
    host = os.path.abspath(args["host_file"])
    if not os.path.isfile(host):
        raise Refused(f"no file {host}")
    out = badgelink(args, "fs", "upload", args["badge_file"], host, timeout=3600)
    return f"{host} -> {args['badge_file']} ({os.path.getsize(host)} bytes); check the size on the card\n{out[-300:]}"


def p4port(args, *words):
    env = dict(os.environ, P4PORT_DIR=os.path.join(project_dir(args), "build"))
    r = subprocess.run([os.path.join(SCRIPTS, "p4port.sh"), *words], capture_output=True, text=True,
                       timeout=30, env=env, cwd=project_dir(args))
    return r.returncode, (r.stdout + r.stderr).strip()


def t_console_find(args):
    if usb_mode() == "badgelink":
        code, out = p4port(args, "--learn")
        if code:
            raise Refused(f"p4port.sh --learn failed: {out}")
        return ("learned the P4's USB port (BadgeLink mode), stored in the project's build/. "
                "Start an app, then call console_find again for its tty.")
    code, out = p4port(args)
    if code:
        raise Refused(f"p4port.sh found no P4 console: {out}. Learn the port first: call console_find "
                      "while the badge is in BadgeLink mode")
    return out


def t_console_read(args):
    if args.get("send"):
        need_claim(args)
    seconds = max(1.0, min(float(args.get("seconds") or 10), 120.0))
    cmd = [venv_python(args), os.path.join(SCRIPTS, "p4console.py"), "--seconds", str(seconds)]
    if args.get("send"):
        cmd += ["--send", args["send"]]
    env = dict(os.environ, P4PORT_DIR=os.path.join(project_dir(args), "build"))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds + 30, env=env, cwd=project_dir(args))
    out = (r.stdout + r.stderr)
    if r.returncode:
        raise Refused(f"p4console.py failed ({r.returncode}): {out[-1500:]}")
    return out[-20000:] or "(nothing printed)"


HOLDER = {"type": "string", "description": "your session's name, the same in every call"}
PROJECT = {"type": "string", "description": "the app's project folder (default: this session's)"}
TOOLS = {
    "badge_status": (t_status, "Is a Tanmatsu on USB, in which mode (badgelink, debug, absent), who holds it, which ttys exist.",
                     {}, []),
    "badge_claim": (t_claim, "Claim the shared badge before uploading, starting or playtesting. Fails while another "
                    "session holds it. Claim again to extend or to change the SD folders.",
                    {"holder": HOLDER, "purpose": {"type": "string", "description": "what you will do, for the others"},
                     "minutes": {"type": "integer", "description": "how long, 1 to 120 (default 15)"},
                     "sd_folders": {"type": "array", "items": {"type": "string"},
                                    "description": "your own folders on the SD card that you may write, "
                                                   "e.g. /sd/<game>, /sd/apps/<slug>"}},
                    ["holder", "purpose"]),
    "badge_release": (t_release, "Release your claim when done.", {"holder": HOLDER}, ["holder"]),
    "appfs_list": (t_appfs_list, "AppFS room and the installed apps (badgelink).", {"holder": HOLDER}, []),
    "appfs_install": (t_install, "Upload an app to AppFS over badgelink, after checking that it fits: an upload "
                      "without room would delete the old copy first. Needs your claim. Never flashes.",
                      {"holder": HOLDER, "file": {"type": "string", "description": "the app's .bin"},
                       "slug": {"type": "string"}, "title": {"type": "string"},
                       "version": {"type": "integer", "description": "revision number"}, "project_dir": PROJECT},
                      ["holder", "file", "slug"]),
    "app_start": (t_start, "Start an installed app by slug. Needs your claim.",
                  {"holder": HOLDER, "slug": {"type": "string"}, "arg": {"type": "string"}, "project_dir": PROJECT},
                  ["holder", "slug"]),
    "fs_list": (t_fs_list, "List a folder on the badge (default /sd).",
                {"holder": HOLDER, "path": {"type": "string"}, "project_dir": PROJECT}, []),
    "fs_download": (t_fs_download, "Copy a file from the badge (an SD log, a crash record) to this machine.",
                    {"holder": HOLDER, "badge_file": {"type": "string"}, "host_file": {"type": "string"},
                     "project_dir": PROJECT}, ["badge_file", "host_file"]),
    "fs_upload": (t_fs_upload, "Copy a file to the badge. /int (internal FAT) is a playground: no claim needed. "
                  "/sd is guarded: needs your claim with that folder in sd_folders. Slow (about 70 KB/s): big "
                  "game data goes by card reader.",
                  {"holder": HOLDER, "badge_file": {"type": "string"}, "host_file": {"type": "string"},
                   "project_dir": PROJECT}, ["holder", "badge_file", "host_file"]),
    "console_find": (t_console_find, "Find the P4's console tty (p4port.sh). In BadgeLink mode it learns the P4's "
                     "USB port; while an app runs it prints the tty. Opens no port.",
                     {"project_dir": PROJECT}, []),
    "console_read": (t_console_read, "Read the P4's console for some seconds, without resetting the chip "
                     "(p4console.py). `send` writes one line first (for example BADGELINK) and needs your claim.",
                     {"holder": HOLDER, "seconds": {"type": "number"}, "send": {"type": "string"},
                      "project_dir": PROJECT}, []),
}


# --- MCP over stdio --------------------------------------------------------------

def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": version, "capabilities": {"tools": {}},
            "serverInfo": {"name": "tanmatsu", "version": "0.1.0"},
            "instructions": "Claim the badge (badge_claim) before you upload, start or playtest, and release it "
                            "after. Install with appfs_install, never by flashing."}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {"name": name, "description": desc,
             "inputSchema": {"type": "object", "properties": props, "required": req}}
            for name, (_, desc, props, req) in TOOLS.items()]}}
    if method == "tools/call":
        params = msg.get("params") or {}
        tool = TOOLS.get(params.get("name"))
        if not tool:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"no tool {params.get('name')}"}}
        try:
            text, error = tool[0](params.get("arguments") or {}), False
        except Refused as e:
            text, error = str(e), True
        except KeyError as e:
            text, error = f"missing argument {e}", True
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            text, error = f"{type(e).__name__}: {e}", True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": error}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
