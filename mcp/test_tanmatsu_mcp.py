#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Tests for tanmatsu_mcp.py with a fake badgelink and a fake lsusb: python3 mcp/test_tanmatsu_mcp.py

Each "session" is one long-running server process, as in Claude Code.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tanmatsu_mcp.py")

# The real `appfs list` prints a table with " | " between the cells.
FAKE_BADGELINK = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/calls.log"
case "$1 $2" in
  "appfs usage") echo "Usage: 7360K / 8128K (90%)";;
  "appfs list") printf 'Slug             | Title | Version | Size\\ncom.example.old  | Old   | 1       | 1213K\\ncom.other.big    | Big   | 3       | 3000K\\n';;
  "appfs upload") echo "Upload done";;
  "fs list") echo "dir  /sd/apps";;
  "fs download") [ "$3" = "/sd/missing" ] && { : > "$4"; echo "not found"; exit 1; }; echo data > "$4";;
  *) echo "ok";;
esac
"""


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
        return r["isError"], r["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def main():
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        bl = os.path.join(tmp, "badgelink.sh")
        with open(bl, "w") as f:
            f.write(FAKE_BADGELINK)
        os.chmod(bl, 0o755)
        usb = os.path.join(tmp, "usb.txt")
        lsusb = os.path.join(tmp, "lsusb.sh")
        with open(lsusb, "w") as f:
            f.write(f"#!/bin/sh\ncat {usb}\n")
        os.chmod(lsusb, 0o755)
        env = dict(os.environ, TANMATSU_BADGELINK=bl, TANMATSU_LSUSB=lsusb,
                   TANMATSU_BADGE_STATE=os.path.join(tmp, "state"), CLAUDE_PROJECT_DIR=tmp)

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
        check("other session cannot use badgelink", b.call("appfs_list"), True, "held by a")
        check("other session cannot read the console", b.call("console_read", seconds=1), True, "held by a")
        check("console: bad until pattern", a.call("console_read", seconds=1, until="("), True,
              "not a regular expression")
        check("console: grep must be text", a.call("console_read", seconds=1, grep=["x"]), True,
              "must be a regular expression")
        check("list", a.call("appfs_list"), False, "12 pages of 64K free")

        before = uploads()
        check("over 50 pages", a.call("appfs_install", file=bin_of(51), slug="x"), True, "at most 50")
        check("no room", a.call("appfs_install", file=bin_of(40), slug="com.example.new"), True, "short")
        check("dash slug", a.call("appfs_install", file=bin_of(2), slug="--help"), True, "plain value")
        expect("no upload ran for refused installs", uploads() == before)
        check("fits with the old copy's pages (real table)",
              a.call("appfs_install", file=bin_of(30), slug="com.example.old", title="Old", version=2),
              False, "installed com.example.old")

        check("SD outside claimed folders", a.call("fs_upload", badge_file="/sd/other/save.dat", host_file=bin_of(1)),
              True, "outside the SD folders")
        check("claim with folder", a.call("badge_claim", holder="a", purpose="test", sd_folders=["/sd/Game"]),
              False, "/sd/game")
        check("no escape with ..", a.call("fs_upload", badge_file="/sd/game/../other/x", host_file=bin_of(1)),
              True, "outside the SD folders")
        check("SD inside folder, any case", a.call("fs_upload", badge_file="/SD/GAME/data.bin", host_file=bin_of(1)),
              False, "data.bin")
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

        check("release by other refused", b.call("badge_release"), True, "not yours")
        check("release", a.call("badge_release"), False, "released")
        check("free again", b.call("badge_status"), False, "claim: free")
        check("list when free", b.call("appfs_list"), False, "pages of 64K free")
        check("/int free without claim", b.call("fs_upload", badge_file="/int/test.txt", host_file=bin_of(1)),
              False, "/int/test.txt")
        check("other roots refused", b.call("fs_upload", badge_file="/flash/x", host_file=bin_of(1)),
              True, "write under /int")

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
        for s in sessions + [a, b]:
            s.close()

    passed = sum(results)
    print(f"{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
