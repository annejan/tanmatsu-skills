#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Tests for tanmatsu_mcp.py with a fake badgelink, lsusb, console and OpenOCD: python3 mcp/test_tanmatsu_mcp.py

Each "session" is one long-running server process, as in Claude Code.
"""
import base64
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
import zlib

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tanmatsu_mcp.py")

# The real `appfs list` prints a table with " | " between the cells.
FAKE_BADGELINK = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/calls.log"
case "$1 $2" in
  "appfs usage") echo "Usage: 7360K / 8128K (90%)";;
  "appfs list") printf 'Slug             | Title | Version | Size\\ncom.example.old  | Old   | 1       | 1213K\\ncom.other.big    | Big   | 3       | 3000K\\n';;
  "appfs upload") echo "Upload done";;
  "appfs stat") printf 'Slug:    %s\nSize:    1965980\n' "$3";;
  "--timeout 30") cat "$(dirname "$0")/crc.txt";;
  "fs list") [ "$3" = "/sd/apps/com.example.old" ] && printf 'type | path\n-----+--------------\nfile | app.bin\nfile | bios.bin\nfile | metadata.json\n' || echo "dir  /sd/apps";;
  "fs stat") printf 'Type:     file\nSize:     4242\nCreated:  2026-01-01 00:00:00\n';;
  "fs download") [ "$3" = "/sd/missing" ] && { : > "$4"; echo "not found"; exit 1; }
     case "$3" in */metadata.json) cat "$(dirname "$0")/meta.json" > "$4";; *) echo data > "$4";; esac;;
  *) echo "ok";;
esac
"""

# The launcher answers the second BADGELINK only, as it did on the badge.
FAKE_CONSOLE = """import os, sys
tmp = os.environ["FAKE_TMP"]
with open(os.path.join(tmp, "sends.log"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
if open(os.path.join(tmp, "sends.log")).read().count("BADGELINK") >= 2:
    with open(os.path.join(tmp, "usb.txt"), "w") as f:
        f.write("Bus 1 Device 3: ID 16d0:0f9a MCS Tanmatsu\\n")
print("OK switching")
"""

FAKE_JTAG = """#!/bin/sh
echo "$@" >> "$FAKE_TMP/jtag.log"
case "$*" in
  *"RECOVER memory"*) [ -e "$FAKE_TMP/memory.txt" ] && cat "$FAKE_TMP/memory.txt";;
  *"read_memory 0x40001000 8 16"*)
    if [ -e "$FAKE_TMP/other-build" ]; then echo "RECOVER: other code: 0x13 0x01"; else echo "RECOVER: pc set"; fi;;
  *"rom reset"*) echo "RECOVER seen cpu0: pc (/32): 0x4ff0010a sp (/32): 0x4feffc10"; echo "RECOVER: rom reset";;
  *) echo "RECOVER: pc set";;
esac
"""


def jal(offset):
    """A RISC-V `jal ra, offset`, as bytes."""
    o = offset & 0x1fffff
    return struct.pack("<I", (o >> 20 & 1) << 31 | (o >> 1 & 0x3ff) << 21 | (o >> 11 & 1) << 20
                       | (o >> 12 & 0xff) << 12 | 1 << 7 | 0x6f)


def restart_code(first, second):
    """bsp_device_restart_to_launcher as the compiler makes it: two calls with fixed code around them."""
    return bytes.fromhex("411106c6") + jal(first) + bytes.fromhex("2326050023280500") + jal(second)


def tiny_elf(path, name, address=0x40001000, code=bytes(range(16))):
    """A 32-bit RISC-V ELF with one function (16 bytes, 0 to 15, unless given) and its symbol."""
    strtab = b"\0" + name.encode() + b"\0"
    symtab = bytes(16) + struct.pack("<IIIBBH", 1, address, len(code), 0x12, 0, 1)
    code_at = 52 + 32
    sym_at = code_at + len(code)
    str_at = sym_at + len(symtab)
    sh_at = str_at + len(strtab) + 1
    header = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack(
        "<HHIIIIIHHHHHH", 2, 243, 1, address, 52, sh_at, 0, 52, 32, 1, 40, 4, 3)
    load = struct.pack("<8I", 1, code_at, address, address, len(code), len(code), 5, 1)
    sections = (bytes(40) + struct.pack("<10I", 0, 2, 0, 0, sym_at, len(symtab), 2, 1, 4, 16)
                + struct.pack("<10I", 0, 3, 0, 0, str_at, len(strtab), 0, 0, 1, 0)
                + struct.pack("<10I", 0, 3, 0, 0, str_at, 1, 0, 0, 1, 0))
    with open(path, "wb") as f:
        f.write(header + load + code + symtab + strtab + b"\0" + sections)
    return path


class Session:
    def __init__(self, env):
        self.p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, env=env)
        self.n = 0
        self.send({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")

    def send(self, msg):
        self.p.stdin.write((msg if isinstance(msg, str) else json.dumps(msg)) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, **arguments):
        self.n += 1
        r = self.send({"jsonrpc": "2.0", "id": self.n, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}})["result"]
        self.blocks = r["content"]
        return r["isError"], r["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


# ffmpeg: for the camera it writes the frames asked for, for the microphone it copies mic.wav.
FAKE_FFMPEG = """#!/bin/sh
d=$(dirname "$0"); echo "$@" >> "$d/ffmpeg.log"
for a; do last=$a; done
case "$*" in
  *v4l2*) [ -f "$d/camera-busy" ] && { echo "Device or resource busy"; exit 1; }
     n=$(echo "$*" | sed 's/.*-frames:v \\([0-9]*\\).*/\\1/'); i=1
     while [ "$i" -le "$n" ]; do printf 'JPEG%s' "$i" > "$(echo "$last" | sed "s/%d/$i/")"; i=$((i+1)); done;;
  *pulse*) cp "$d/mic.wav" "$last";;
esac
"""


FAKE_V4L2CTL = """#!/bin/sh
d=$(dirname "$0"); echo "$@" >> "$d/v4l2.log"
case "$*" in
  *"-C auto_exposure"*) echo "auto_exposure: 3";;
  *exposure_time_absolute=9999*) echo "VIDIOC_S_EXT_CTRLS: failed: Numerical result out of range"; exit 255;;
esac
"""


def main():
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        bl = os.path.join(tmp, "badgelink.sh")
        with open(bl, "w") as f:
            f.write(FAKE_BADGELINK)
        os.chmod(bl, 0o755)
        with open(os.path.join(tmp, "meta.json"), "w") as f:
            f.write('{"application": [{"targets": ["tanmatsu"], "type": "appfs", "executable": "app.bin"}]}')
        usb = os.path.join(tmp, "usb.txt")
        lsusb = os.path.join(tmp, "lsusb.sh")
        with open(lsusb, "w") as f:
            f.write(f"#!/bin/sh\ncat {usb}\n")
        os.chmod(lsusb, 0o755)
        scripts = os.path.join(tmp, "scripts")
        os.mkdir(scripts)
        with open(os.path.join(scripts, "p4console.py"), "w") as f:
            f.write(FAKE_CONSOLE)
        with open(os.path.join(scripts, "p4jtag.sh"), "w") as f:
            f.write(FAKE_JTAG)
        os.chmod(os.path.join(scripts, "p4jtag.sh"), 0o755)
        ffmpeg = os.path.join(tmp, "ffmpeg.sh")
        with open(ffmpeg, "w") as f:
            f.write(FAKE_FFMPEG)
        os.chmod(ffmpeg, 0o755)
        v4l2ctl = os.path.join(tmp, "v4l2ctl.sh")
        with open(v4l2ctl, "w") as f:
            f.write(FAKE_V4L2CTL)
        os.chmod(v4l2ctl, 0o755)
        # video0 is a virtual camera, video1 a real one, video2 its second node.
        video_sys = os.path.join(tmp, "v4l")
        os.mkdir(video_sys)
        for name, index, where in (("video0", 0, "virtual"), ("video1", 0, "usb"), ("video2", 1, "usb")):
            os.makedirs(os.path.join(tmp, where, name))
            with open(os.path.join(tmp, where, name, "index"), "w") as f:
                f.write(f"{index}\n")
            os.symlink(os.path.join(tmp, where, name), os.path.join(video_sys, name))
        # The microphone: a start click, then silence with a DC offset, then a 1 kHz tone.
        rate = 16000
        sound = ([20000] * rate + [-4000] * rate
                 + [int(-4000 + 8000 * math.sin(2 * math.pi * 1000 * i / rate)) for i in range(rate)])
        with wave.open(os.path.join(tmp, "mic.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes(struct.pack(f"<{len(sound)}h", *sound))
        env = dict(os.environ, TANMATSU_BADGELINK=bl, TANMATSU_LSUSB=lsusb, TANMATSU_SCRIPTS=scripts, FAKE_TMP=tmp,
                   TANMATSU_BADGE_STATE=os.path.join(tmp, "state"), CLAUDE_PROJECT_DIR=tmp,
                   TANMATSU_FFMPEG=ffmpeg, TANMATSU_VIDEO_SYS=video_sys, TANMATSU_V4L2CTL=v4l2ctl)
        for name in ("TANMATSU_CAMERA", "TANMATSU_MIC"):
            env.pop(name, None)

        def log(name):
            try:
                return open(os.path.join(tmp, name)).read()
            except OSError:
                return ""

        def usb_is(text):
            with open(usb, "w") as f:
                f.write(text)

        def bin_of(pages):
            path = os.path.join(tmp, f"app{pages}.bin")
            with open(path, "wb") as f:
                f.write(b"\0" * (pages * 65536 - 100))
            return path

        def uploads():
            try:
                return open(os.path.join(tmp, "calls.log")).read().count("upload")
            except OSError:
                return 0

        def check(label, got, want_error, needle=None):
            error, text = got
            ok = error == want_error and (needle is None or needle in text)
            results.append(ok)
            if not ok:
                print(f"FAIL {label}: error={error} text={text!r}")

        def expect(label, ok):
            results.append(ok)
            if not ok:
                print(f"FAIL {label}")

        a, b = Session(env), Session(env)

        tools = [t["name"] for t in a.send({"jsonrpc": "2.0", "id": 99, "method": "tools/list"})["result"]["tools"]]
        expect("no flash or delete tool", not any("flash" in n or "delete" in n for n in tools)
               and "appfs_install" in tools)
        r = a.send({"jsonrpc": "2.0", "id": 98, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})
        expect("unknown protocol version", r["result"]["protocolVersion"] == "2025-06-18")
        expect("array request", a.send("[1, 2]")["error"]["code"] == -32600)
        expect("not JSON", a.send("{not json")["error"]["code"] == -32700)

        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        check("status debug", a.call("badge_status"), False, "USB: debug")
        check("list needs badgelink mode", a.call("appfs_list"), True, "not in BadgeLink mode")

        usb_is("Bus 1 Device 3: ID 16d0:0f9a MCS Tanmatsu\n")
        check("bad minutes does not kill the server", a.call("badge_claim", holder="a", purpose="x", minutes=[1]),
              True, "minutes must be")
        check("install needs claim", a.call("appfs_install", file=bin_of(2), slug="com.example.old"),
              True, "claim the badge first")
        check("claim", a.call("badge_claim", holder="a", purpose="test"), False, "claimed by a")
        check("second claim refused", b.call("badge_claim", holder="b", purpose="other"), True, "held by a")
        check("same name, other session", b.call("app_start", slug="x"), True, "claim the badge first")
        check("other session may list", b.call("appfs_list"), False, "12 pages of 64K free")
        check("other session may stat", b.call("fs_stat", path="/sd/apps/x/app.bin"), False, "Size:")
        check("other session cannot download", b.call("fs_download", badge_file="/sd/x", host_file="x.bin"),
              True, "held by a")
        check("claim with a wait gives up", b.call("badge_claim", holder="b", purpose="other", wait_seconds=1),
              True, "still after 1 s")
        # A wait that ran out keeps its place: b asked before c, so b gets the badge first.
        c = Session(env)
        got_b, got_c = [], []
        later = threading.Thread(target=lambda: got_c.append(
            c.call("badge_claim", holder="c", purpose="later", wait_seconds=20)))
        later.start()
        for _ in range(50):
            if "c (" in a.call("badge_status")[1]:
                break
            time.sleep(0.1)
        again = threading.Thread(target=lambda: got_b.append(
            b.call("badge_claim", holder="b", purpose="again", wait_seconds=20)))
        again.start()
        time.sleep(0.5)
        status = a.call("badge_status")[1]
        expect("a wait that ran out keeps its place", "b (" in status and "c (" in status
               and status.index("b (") < status.index("c ("))
        a.call("badge_release")
        again.join()
        check("the session that asked first gets the badge", got_b[0], False, "claimed by b")
        b.call("badge_release")
        later.join()
        check("then the next one", got_c[0], False, "claimed by c")
        c.call("badge_release")
        check("claim again", a.call("badge_claim", holder="a", purpose="test"), False, "claimed by a")
        check("other session cannot read the console", b.call("console_read", seconds=1), True, "held by a")
        check("console: bad until pattern", a.call("console_read", seconds=1, until="("), True,
              "not a regular expression")
        check("console: grep must be text", a.call("console_read", seconds=1, grep=["x"]), True,
              "must be a regular expression")
        check("list", a.call("appfs_list"), False, "12 pages of 64K free")

        # The learned console port is shared: a project that never learned it takes the machine's copy,
        # and a project that learned it later replaces that copy.
        old, new = os.path.join(tmp, "old-project"), os.path.join(tmp, "new-project")
        os.makedirs(os.path.join(old, "build"))
        for name, text in ((".p4_usb_port", "7-1.3\n"), (".p4_serials", "AA:BB\n")):
            with open(os.path.join(old, "build", name), "w") as f:
                f.write(text)
        past = time.time() - 100
        os.utime(os.path.join(old, "build", ".p4_usb_port"), (past, past))
        a.call("console_read", seconds=1, project_dir=old)
        expect("a learned port goes to the machine's copy", log("state/p4port/.p4_usb_port") == "7-1.3\n"
               and log("state/p4port/.p4_serials") == "AA:BB\n")
        a.call("console_read", seconds=1, project_dir=new)
        expect("a new project takes the machine's copy", log("new-project/build/.p4_usb_port") == "7-1.3\n"
               and log("new-project/build/.p4_serials") == "AA:BB\n")
        with open(os.path.join(new, "build", ".p4_usb_port"), "w") as f:
            f.write("7-2.1\n")
        a.call("console_read", seconds=1, project_dir=new)
        expect("a newer learning replaces the machine's copy", log("state/p4port/.p4_usb_port") == "7-2.1\n")
        a.call("console_read", seconds=1, project_dir=old)
        expect("and reaches the project that had the old port", log("old-project/build/.p4_usb_port") == "7-2.1\n")
        os.remove(os.path.join(tmp, "sends.log"))  # the console reads above are not part of the later counts

        before = uploads()
        check("over 50 pages", a.call("appfs_install", file=bin_of(51), slug="x"), True, "at most 50")
        check("no room", a.call("appfs_install", file=bin_of(40), slug="com.example.new"), True, "short")
        check("dash slug", a.call("appfs_install", file=bin_of(2), slug="--help"), True, "plain value")
        expect("no upload ran for refused installs", uploads() == before)
        check("fits with the old copy's pages (real table)",
              a.call("appfs_install", file=bin_of(30), slug="com.example.old", title="Old", version=2),
              False, "installed com.example.old")
        got = a.call("appfs_install", file=bin_of(30), slug="com.example.old", version=2)
        check("install warns about the card's copy", got, False, "WARNING: /sd/apps/com.example.old/app.bin")
        expect("install says how old the file is, and the AppFS row", "built 0 s ago" in got[1]
               and "AppFS now: com.example.old" in got[1])
        check("no card copy, no warning", a.call("appfs_install", file=bin_of(2), slug="com.other.big"), False,
              "pages left")
        expect("no card copy, no warning (text)", "WARNING" not in a.call("appfs_install", file=bin_of(2),
                                                                           slug="com.other.big")[1])
        expect("install: no checksum from the badge", "crc32 of com.example.old not read" in got[1])
        with open(os.path.join(tmp, "crc.txt"), "w") as f:
            f.write("0x%08x\n" % zlib.crc32(open(bin_of(2), "rb").read()))
        check("verify: the same file", b.call("appfs_verify", file=bin_of(2), slug="com.example.old"), False,
              "AppFS holds this file")
        got = b.call("appfs_verify", file=bin_of(30), slug="com.example.old")
        check("verify: another build", got, False, "AppFS holds ANOTHER build")
        expect("verify: same size, built elsewhere", "Both are 1965980 bytes" in got[1])
        check("verify: not in AppFS", b.call("appfs_verify", file=bin_of(2), slug="com.example.gone"), False,
              "com.example.gone is NOT in AppFS")
        check("verify: another size", b.call("appfs_verify", file=bin_of(1), slug="com.example.old"), False,
              "It is 1965980 bytes, the file 65436")
        expect("verify: the card's copy", "/sd/apps/com.example.old/app.bin: 4242 bytes, ANOTHER build" in got[1])
        before = uploads()
        check("update_card_copy needs the folder in the claim",
              a.call("appfs_install", file=bin_of(30), slug="com.example.old", update_card_copy=True),
              False, "was not replaced: /sd/apps/com.example.old/app.bin is outside the SD folders")
        expect("only the AppFS upload ran", uploads() == before + 1)
        a.call("badge_claim", holder="a", purpose="test", sd_folders=["/sd/apps/com.example.old"])
        check("update_card_copy",
              a.call("appfs_install", file=bin_of(30), slug="com.example.old", update_card_copy=True),
              False, "/sd/apps/com.example.old/app.bin replaced by this build (it was 4242 bytes)")
        expect("AppFS and card uploads ran", uploads() == before + 3)
        check("list with sizes", a.call("fs_list", path="/sd/apps/com.example.old", sizes=True), False,
              "      4242  app.bin")
        same = os.path.join(tmp, "same.bin")
        with open(same, "wb") as f:
            f.write(b"\1" * 4242)
        check("install: a card copy of the same size is only compared by size",
              a.call("appfs_install", file=same, slug="com.example.old"), False, "Only the size is compared")
        before = uploads()
        check("update_card_copy replaces a copy of the same size too",
              a.call("appfs_install", file=same, slug="com.example.old", update_card_copy=True),
              False, "app.bin replaced by this build (it was 4242 bytes)")
        expect("AppFS and card uploads ran for the same size", uploads() == before + 2)
        got = a.call("appfs_install", file=bin_of(30), slug="com.example.old")
        expect("install: an asset .bin is no card copy", "bios.bin" not in got[1] and "app.bin" in got[1])
        expect("verify: an asset .bin is no card copy",
               "bios.bin" not in b.call("appfs_verify", file=bin_of(1), slug="com.example.old")[1])
        with open(os.path.join(tmp, "meta.json"), "w") as f:
            f.write("not json")
        before = uploads()
        got = a.call("appfs_install", file=bin_of(30), slug="com.example.old", update_card_copy=True)
        expect("install: executable not known, nothing replaced on the card",
               uploads() == before + 1 and got[1].count("Not replaced") == 2 and "WARNING" not in got[1])
        check("verify: executable not known", b.call("appfs_verify", file=bin_of(1), slug="com.example.old"), False,
              "bios.bin: 4242 bytes, the app's binary or an asset")

        check("SD outside claimed folders", a.call("fs_upload", badge_file="/sd/other/save.dat", host_file=bin_of(1)),
              True, "outside the SD folders")
        check("claim with folder", a.call("badge_claim", holder="a", purpose="test", sd_folders=["/sd/Game"]),
              False, "/sd/game")
        check("no escape with ..", a.call("fs_upload", badge_file="/sd/game/../other/x", host_file=bin_of(1)),
              True, "outside the SD folders")
        check("SD inside folder, any case", a.call("fs_upload", badge_file="/SD/GAME/data.bin", host_file=bin_of(1)),
              False, "data.bin")
        check("mkdir outside claimed folders", a.call("fs_mkdir", path="/sd/other"), True, "outside the SD folders")
        check("mkdir of the claimed folder", a.call("fs_mkdir", path="/sd/Game/"), False, "made /sd/Game")
        check("mkdir under /int blocked while another holds", b.call("fs_mkdir", path="/int/t"), True, "held by a")
        check("whole card refused", a.call("badge_claim", holder="a", purpose="t", sd_folders=["/sd"]),
              True, "your own folders")
        check("all apps refused", a.call("badge_claim", holder="a", purpose="t", sd_folders=["/sd/apps"]),
              True, "your own folders")
        check("/int blocked while another holds", b.call("fs_upload", badge_file="/int/t.txt", host_file=bin_of(1)),
              True, "held by a")

        keep = os.path.join(tmp, "keep.txt")
        with open(keep, "w") as f:
            f.write("precious")
        check("download refuses to overwrite", a.call("fs_download", badge_file="/sd/x", host_file="keep.txt"),
              True, "exists")
        check("failed download", a.call("fs_download", badge_file="/sd/missing", host_file="keep.txt", overwrite=True),
              True, "failed")
        expect("failed download keeps the host file", open(keep).read() == "precious")
        check("download, relative to the project", a.call("fs_download", badge_file="/sd/log.txt", host_file="log.txt"),
              False, os.path.join(tmp, "log.txt"))

        # A hung app: back to the launcher over JTAG, then BadgeLink mode on the second BADGELINK.
        elf = tiny_elf(os.path.join(tmp, "app.elf"), "bsp_device_restart_to_launcher")
        check("recover: not in BadgeLink mode", a.call("badge_recover", elf=elf), True, "nothing to recover")
        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        check("recover needs the claim", b.call("badge_recover", elf=elf), True, "claim the badge first")
        check("recover: an ELF without the function",
              a.call("badge_recover", elf=tiny_elf(os.path.join(tmp, "other.elf"), "main")), True, "no function")
        check("recover: not an ELF", a.call("badge_recover", elf=bl), True, "not a 32-bit little-endian ELF")
        open(os.path.join(tmp, "other-build"), "w").close()
        check("recover: another app runs", a.call("badge_recover", elf=elf), True,
              "its code could not be read: another app or another BSP runs")
        expect("recover: no BADGELINK after a refusal", log("sends.log") == "")
        # A build of the same app from before the ELF runs: the function is 848 bytes lower. What it calls
        # first moved with it, what it calls second did not. A copy with another first call is not it.
        new = tiny_elf(os.path.join(tmp, "new.elf"), "bsp_device_restart_to_launcher",
                       code=restart_code(0x12bea, -0x6194))
        start = 0x40001000 - 8192

        def memory(*copies):
            image = bytearray(16384)
            for at, code in copies:
                image[at - start:at - start + len(code)] = code
            with open(os.path.join(tmp, "memory.txt"), "w") as f:
                f.write("RECOVER memory: " + " ".join(hex(b) for b in image) + "\n")

        moved = (0x40001000 - 848, restart_code(0x12bea, -0x6194 + 848))
        memory(moved, (start + 2000, restart_code(0x12bea + 2, -0x6194 + 6192)))
        os.remove(os.path.join(tmp, "jtag.log"))
        check("recover: an older build of the same app runs", a.call("badge_recover", elf=new), False,
              "(0x40000cb0, new.elf; an older or newer build than this ELF runs, the function was found 848 bytes "
              "lower by its code); in BadgeLink mode")
        expect("recover: the moved function's own code is compared",
               "read_memory 0x40000cb0 8 16" in log("jtag.log") and "{ reg pc 0x40000cb0; echo" in log("jtag.log")
               and "b {%s}" % " ".join(str(b) for b in moved[1][:16]) in log("jtag.log")
               and "read_memory 0x3ffff000 8 8192] [read_memory 0x40001000 8 8192]" in log("jtag.log"))
        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        os.remove(os.path.join(tmp, "sends.log"))
        memory(moved, (start + 3000, restart_code(0x12bea, -0x6194 + 8192 - 3000)))
        check("recover: the function is there twice", a.call("badge_recover", elf=new), True,
              "the function is there 2 times")
        memory((start + 2000, restart_code(0x12bea + 2, -0x6194 + 6192)))
        check("recover: the function is not there", a.call("badge_recover", elf=new), True,
              "the function is not there: another app or another BSP runs")
        expect("recover: no BADGELINK after these refusals", log("sends.log") == "")
        os.remove(os.path.join(tmp, "other-build"))
        os.remove(os.path.join(tmp, "memory.txt"))
        check("recover", a.call("badge_recover", elf="app.elf"), False,
              "(0x40001000, app.elf); in BadgeLink mode after 2 BADGELINK")
        expect("recover: the OpenOCD commands", "{ reg pc 0x40001000; echo {RECOVER: pc set} }" in log("jtag.log")
               and "read_memory 0x40001000 8 16" in log("jtag.log")
               and "b {0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15}" in log("jtag.log")
               and log("jtag.log").rstrip().endswith("-c shutdown"))
        check("badgelink_mode when already there", a.call("badgelink_mode"), False, "in BadgeLink mode already")
        check("recover: rom_reset is for debug mode too", a.call("badge_recover", rom_reset=True), True,
              "nothing to recover")
        # The last resort: no ELF, the start selection cleared by hand, the ROM's reset.
        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        os.remove(os.path.join(tmp, "jtag.log"))
        got = a.call("badge_recover", rom_reset=True, elf="no-such.elf")
        check("recover: rom_reset", got, False, "in BadgeLink mode")
        expect("recover: rom_reset says where the app was", "cpu0: pc (/32): 0x4ff0010a sp (/32): 0x4feffc10" in got[1])
        expect("recover: rom_reset's OpenOCD commands",
               "write_memory 0x5010800c 32 {0 0}" in log("jtag.log") and "reg pc 0x4fc00094" in log("jtag.log")
               and "reg sp 0x4ff3e800" in log("jtag.log") and log("jtag.log").rstrip().endswith("-c shutdown"))
        check("badgelink_mode needs the claim", b.call("badgelink_mode"), True, "claim the badge first")

        check("release by other refused", b.call("badge_release"), True, "not yours")
        waiting = []
        waiter = threading.Thread(target=lambda: waiting.append(
            b.call("badge_claim", holder="b", purpose="waited", wait_seconds=20)))
        waiter.start()
        for _ in range(50):
            if "waiting for it, oldest first: b (" in a.call("badge_status")[1]:
                break
            time.sleep(0.1)
        expect("status names the waiter", "waiting for it, oldest first: b (" in a.call("badge_status")[1])
        check("release", a.call("badge_release"), False, "released")
        got = a.call("badge_claim", holder="a", purpose="again")
        expect("a claim without a wait does not pass a waiter",
               got[0] and ("b (" in got[1] or "held by b" in got[1]))
        waiter.join()
        check("claim with a wait gets the badge", waiting[0], False, "claimed by b")
        expect("status: b holds it, nobody waits", "held by b" in a.call("badge_status")[1]
               and "waiting for it" not in a.call("badge_status")[1])
        check("release after the wait", b.call("badge_release"), False, "released. Tell the sessions")
        check("free again", b.call("badge_status"), False, "claim: free")
        b.call("badge_claim", holder="b", purpose="leave an app running")
        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        check("release with an app still running says so", b.call("badge_release"), False,
              "released, but USB: debug")
        usb_is("Bus 1 Device 3: ID 16d0:0f9a MCS Tanmatsu\n")
        check("list when free", b.call("appfs_list"), False, "pages of 64K free")
        check("/int free without claim", b.call("fs_upload", badge_file="/int/test.txt", host_file=bin_of(1)),
              False, "/int/test.txt")
        check("other roots refused", b.call("fs_upload", badge_file="/flash/x", host_file=bin_of(1)),
              True, "write under /int")

        # The camera and the microphone, with nobody's claim.
        check("look", b.call("badge_look"), False, "1 picture(s) from /dev/video1")
        expect("look returns the picture", [x["type"] for x in b.blocks] == ["text", "image"]
               and base64.b64decode(b.blocks[1]["data"]) == b"JPEG1" and b.blocks[1]["mimeType"] == "image/jpeg")
        check("look, three frames", b.call("badge_look", frames=3, interval=0.5), False, "3 picture(s)")
        expect("look returns three pictures", len(b.blocks) == 4 and "fps=2" in log("ffmpeg.log"))
        check("look at a named camera", b.call("badge_look", device="/dev/video7"), False, "from /dev/video7")
        expect("look: no exposure asked, the camera's controls untouched", log("v4l2.log") == "")
        check("look with a fixed exposure", b.call("badge_look", exposure=140), False, "exposure 140")
        calls = log("v4l2.log").splitlines()
        expect("exposure: set, then the camera's own mode back",
               len(calls) == 3 and calls[1].endswith("--set-ctrl=auto_exposure=1,exposure_time_absolute=140")
               and calls[2].endswith("--set-ctrl=auto_exposure=3"))
        check("look: exposure out of the camera's range", b.call("badge_look", exposure=9999), True,
              "did not take exposure 9999")
        expect("exposure refused: the camera's own mode back",
               log("v4l2.log").splitlines()[-1].endswith("--set-ctrl=auto_exposure=3"))
        open(os.path.join(tmp, "camera-busy"), "w").close()
        check("look with exposure: the camera is busy", b.call("badge_look", exposure=140), True, "resource busy")
        expect("camera busy: the camera's own mode back",
               log("v4l2.log").splitlines()[-1].endswith("--set-ctrl=auto_exposure=3"))
        os.remove(os.path.join(tmp, "camera-busy"))
        check("look: not a camera", b.call("badge_look", device="/dev/sda"), True, "device must be /dev/video<N>")
        check("look: too many frames", b.call("badge_look", frames=7), True, "frames must be a number from 1 to 6")
        open(os.path.join(tmp, "camera-busy"), "w").close()
        check("look: the camera is busy", b.call("badge_look"), True, "Device or resource busy")
        os.remove(os.path.join(tmp, "camera-busy"))
        got = b.call("badge_listen", seconds=2)
        check("listen", got, False, "2 s from the microphone")
        rows = [line for line in got[1].splitlines() if line.startswith("  second")]
        expect("listen: silence, then a 1 kHz tone, without the start click",
               len(rows) == 2 and "-90.3 dBFS" in rows[0] and "strongest 1000 Hz" in rows[1]
               and "-15.3 dBFS" in rows[1])
        check("listen: too long", b.call("badge_listen", seconds=31), True, "seconds must be a number from 1 to 30")
        off = Session(dict(env, TANMATSU_CAMERA="off", TANMATSU_MIC="off"))
        check("look: switched off", off.call("badge_look"), True, "TANMATSU_CAMERA=off")
        check("listen: switched off", off.call("badge_listen"), True, "TANMATSU_MIC=off")
        off.close()

        # Of six sessions that claim at the same moment, exactly one gets the badge.
        sessions = [Session(env) for _ in range(6)]
        got = []

        def claim(s, i):
            got.append(s.call("badge_claim", holder=f"s{i}", purpose="race"))

        threads = [threading.Thread(target=claim, args=(s, i)) for i, s in enumerate(sessions)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        expect(f"race: one winner of six ({sum(1 for e, _ in got if not e)})", sum(1 for e, _ in got if not e) == 1)
        # A call that waits does not hold up another call of the same server: sub-agents share one.
        # Both requests go in at once; the answers are read by id, in the order they arrive.
        loser = next(s for s in sessions if "this session's" not in s.call("badge_status")[1])
        began = time.time()
        for mid, name, arguments in ((9001, "badge_claim", {"holder": "waits", "purpose": "wait", "wait_seconds": 6}),
                                     (9002, "badge_status", {})):
            loser.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": "tools/call",
                                            "params": {"name": name, "arguments": arguments}}) + "\n")
        loser.p.stdin.flush()
        first = json.loads(loser.p.stdout.readline())
        took = time.time() - began
        second = json.loads(loser.p.stdout.readline())
        expect(f"threads: badge_status answers while a claim of the same server waits ({took:.1f} s)",
               first["id"] == 9002 and took < 4 and second["id"] == 9001 and second["result"]["isError"])

        # The holder of a claim keeps it under its own name only: a sub-agent of the same session, with
        # another name, does not take it over.
        other = [s.call("badge_claim", holder="sub-agent", purpose="take over") for s in sessions]
        expect("claim: another name in the holder's session is refused",
               sum(1 for e, text in other if e and "this same session under the name" in text) == 1
               and all(e for e, _ in other))
        again = [s.call("badge_claim", holder=f"s{i}", purpose="again") for i, s in enumerate(sessions)]
        expect("claim: the holder claims again under its own name", sum(1 for e, _ in again if not e) == 1)
        for s in sessions + [a, b, c]:
            s.close()

    passed = sum(results)
    print(f"{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
