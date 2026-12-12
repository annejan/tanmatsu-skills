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

Standard library only; badgelink comes from a badgelink checkout (its
tools/.venv). The console tools need no venv. MCP over stdio, newline-delimited JSON-RPC 2.0.

Environment:
  TANMATSU_BADGELINK    path to badgelink.sh (default: the project's
                        badgelink/tools/badgelink.sh, else the first one with
                        a .venv under ~/Projects/*/badgelink)
  TANMATSU_BADGE_STATE  folder for the lock files
                        (default ~/.local/state/tanmatsu-badge)
  TANMATSU_LSUSB        lsusb command (tests)
"""
import contextlib
import fcntl
import glob
import json
import os
import re
import secrets
import shlex
import signal
import subprocess
import sys
import tempfile
import time

VERSION = "0.6.0"
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "tanmatsu", "scripts")
PAGE = 65536
MAX_PAGES = 50
UPLOAD_BYTES_PER_S = 50_000  # badgelink measured 60 to 73 KB/s; leave room
STATE = os.environ.get("TANMATSU_BADGE_STATE") or os.path.expanduser("~/.local/state/tanmatsu-badge")
CLAIM_FILE = os.path.join(STATE, "claim.json")
CLAIM_LOCK = os.path.join(STATE, "claim.lock")
USB_LOCK = os.path.join(STATE, "usb.lock")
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


# --- running badgelink ------------------------------------------------------------

def run_group(cmd, timeout, **kw):
    """Run cmd in its own process group; on timeout kill the whole group and wait."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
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


def old_pages(listing, slug):
    for line in listing.splitlines():
        cells = [c.strip() for c in line.split("|")] if "|" in line else line.split()
        if cells and cells[0] == slug and cells[-1].rstrip("K").isdigit():
            return (int(cells[-1].rstrip("K")) + 63) // 64
    return 0


# --- tools --------------------------------------------------------------------

def t_status(args):
    claim = read_claim()
    lines = [f"USB: {usb_mode()}", f"claim: {claim_text(claim)}" + (" (yours)" if mine(claim) else "")]
    if mine(claim):
        lines.append("your SD folders: " + (", ".join(claim.get("sd_folders") or []) or "none"))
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
    with locked(CLAIM_LOCK):
        claim = read_claim()
        if claim and not mine(claim):
            raise Refused(f"the badge is {claim_text(claim)}")
        write_claim({"holder": holder, "purpose": purpose, "sd_folders": folders, "token": TOKEN,
                     "since": time.time(), "expires": time.time() + 60 * minutes})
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
    return "released. Tell the sessions waiting for it, with the AppFS numbers (appfs_list)."


def t_appfs_list(args):
    used_k, total_k, listing = appfs_room(args)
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
    return f"installed {slug}: {size} bytes, {need} pages; {free + old - need} pages left\n{out[-500:]}"


def t_start(args):
    words = ["start", plain("slug", args["slug"])] + ([plain("arg", args["arg"])] if args.get("arg") else [])
    need_claim()
    out = badgelink(args, *words, timeout=60, guard=need_claim)
    return f"started {args['slug']}. The badge leaves BadgeLink mode; the next badgelink call needs the launcher.\n{out[-500:]}"


def badge_path(path):
    path = "/" + os.path.normpath(str(path)).strip("/")
    return path


def t_fs_list(args):
    return badgelink(args, "fs", "list", plain("path", badge_path(args.get("path") or "/sd")), timeout=60)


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


def t_fs_upload(args):
    target = plain("badge_file", badge_path(args["badge_file"]))
    host = host_path(args, args["host_file"])
    if not os.path.isfile(host):
        raise Refused(f"no file {host}")
    seconds = os.path.getsize(host) / UPLOAD_BYTES_PER_S + 30
    low = target.lower()
    if low == "/int" or low.startswith("/int/"):
        guard = not_held_by_other
    elif low.startswith("/sd/"):
        def guard():
            claim = need_claim(seconds)
            folders = claim.get("sd_folders") or []
            if not any(low.startswith(f + "/") for f in folders):
                raise Refused(f"{target} is outside the SD folders of your claim ({', '.join(folders) or 'none'}). "
                              "The SD card holds every port's data: claim again with sd_folders naming your own "
                              "folder (/sd/<game>, /sd/apps/<slug>). /int is free to write.")
    else:
        raise Refused(f"{target}: write under /int (free) or under your own /sd folder")
    guard()
    out = badgelink(args, "fs", "upload", target, host, timeout=seconds * 3, guard=guard)
    return f"{host} -> {target} ({os.path.getsize(host)} bytes); check the size on the card\n{out[-300:]}"


def p4port(args, *words):
    env = dict(os.environ, P4PORT_DIR=os.path.join(project_dir(args), "build"))
    return run_group([os.path.join(SCRIPTS, "p4port.sh"), *words], 30, env=env, cwd=project_dir(args))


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
    env = dict(os.environ, P4PORT_DIR=os.path.join(project_dir(args), "build"))
    code, out = run_group(cmd, seconds + 30, env=env, cwd=project_dir(args))
    if code and not (code == 4 and args.get("until")):
        raise Refused(f"p4console.py failed ({code}): {out[-1500:]}")
    return out[-20000:] or "(nothing printed)"


HOLDER = {"type": "string", "description": "your session's name, for the other sessions to read"}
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
                     "sd_folders": {"type": "array", "items": {"type": "string"},
                                    "description": "your own folders on the SD card that you may write, "
                                                   "e.g. /sd/<game>, /sd/apps/<slug>"}},
                    ["holder", "purpose"]),
    "badge_release": (t_release, "Release your claim when done.", {}, []),
    "appfs_list": (t_appfs_list, "AppFS room and the installed apps (badgelink).", {"project_dir": PROJECT}, []),
    "appfs_install": (t_install, "Upload an app to AppFS over badgelink, after checking that it fits: an upload "
                      "without room would delete the old copy first. Needs your claim. Never flashes.",
                      {"file": {"type": "string", "description": "the app's .bin"},
                       "slug": {"type": "string"}, "title": {"type": "string"},
                       "version": {"type": "integer", "description": "revision number"}, "project_dir": PROJECT},
                      ["file", "slug"]),
    "app_start": (t_start, "Start an installed app by slug. Needs your claim.",
                  {"slug": {"type": "string"}, "arg": {"type": "string"}, "project_dir": PROJECT}, ["slug"]),
    "fs_list": (t_fs_list, "List a folder on the badge (default /sd).",
                {"path": {"type": "string"}, "project_dir": PROJECT}, []),
    "fs_download": (t_fs_download, "Copy a file from the badge (an SD log, a crash record) to this machine. "
                    "Refuses to replace an existing file unless overwrite is true.",
                    {"badge_file": {"type": "string"}, "host_file": {"type": "string"},
                     "overwrite": {"type": "boolean"}, "project_dir": PROJECT}, ["badge_file", "host_file"]),
    "fs_upload": (t_fs_upload, "Copy a file to the badge. /int (internal FAT) is a playground: no claim needed. "
                  "/sd is guarded: needs your claim with that folder in sd_folders. Slow (about 70 KB/s): big "
                  "game data goes by card reader.",
                  {"badge_file": {"type": "string"}, "host_file": {"type": "string"}, "project_dir": PROJECT},
                  ["badge_file", "host_file"]),
    "console_find": (t_console_find, "Find the P4's console tty (p4port.sh). In BadgeLink mode it learns the P4's "
                     "USB port; while an app runs it prints the tty. Opens no port.",
                     {"project_dir": PROJECT}, []),
    "console_read": (t_console_read, "Read the P4's console without resetting the chip (p4console.py), for `seconds` "
                     "(default 10, at most 300). `until` stops at the first line matching a regular expression, "
                     "to watch a run to its end; `grep` returns only matching lines. `send` writes one line "
                     "first (for example BADGELINK) and needs your claim.",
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
                            "only in your own folders. /int is a playground."}}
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
            text, failed = tool[0](arguments), False
        except Refused as e:
            text, failed = str(e), True
        except KeyError as e:
            text, failed = f"missing argument {e}", True
        except Exception as e:  # a bad argument must not take the server down
            text, failed = f"{type(e).__name__}: {e}", True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": failed}}
    return error(mid, -32601, f"no method {method}")


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = error(None, -32700, "not JSON")
        else:
            reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
