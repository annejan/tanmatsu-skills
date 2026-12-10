#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Tests for tanmatsu_mcp.py with a fake badgelink and a fake lsusb: python3 mcp/test_tanmatsu_mcp.py"""
import json
import os
import subprocess
import sys
import tempfile

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tanmatsu_mcp.py")

FAKE_BADGELINK = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/calls.log"
case "$1 $2" in
  "appfs usage") echo "Usage: 7360K / 8128K (90%)";;
  "appfs list") printf 'com.example.old  Old  1  1213K\\ncom.other.big  Big  3  3000K\\n';;
  "appfs upload") echo "Upload done";;
  "fs list") echo "dir  /sd/apps";;
  *) echo "ok";;
esac
"""


def main():
    failed = 0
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
                   TANMATSU_BADGE_STATE=os.path.join(tmp, "state"))

        def usb_is(text):
            with open(usb, "w") as f:
                f.write(text)

        def bin_of(pages):
            path = os.path.join(tmp, f"app{pages}.bin")
            with open(path, "wb") as f:
                f.write(b"\0" * (pages * 65536 - 100))
            return path

        def calls():
            try:
                return open(os.path.join(tmp, "calls.log")).read()
            except OSError:
                return ""

        seq = [0]

        def call(name, **arguments):
            seq[0] += 1
            msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": seq[0], "method": "tools/call",
                     "params": {"name": name, "arguments": arguments}}]
            r = subprocess.run([sys.executable, SERVER], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                               capture_output=True, text=True, env=env, timeout=30)
            replies = [json.loads(line) for line in r.stdout.splitlines()]
            res = replies[-1]["result"]
            return res["isError"], res["content"][0]["text"]

        def check(label, got_error, want_error, text, needle=None):
            nonlocal failed
            if got_error != want_error or (needle and needle not in text):
                failed += 1
                print(f"FAIL {label}: error={got_error} text={text!r}")

        # tools/list answers and has no flash tool
        r = subprocess.run([sys.executable, SERVER], input=json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n", capture_output=True, text=True, env=env)
        names = [t["name"] for t in json.loads(r.stdout)["result"]["tools"]]
        if any("flash" in n or "delete" in n for n in names) or "appfs_install" not in names:
            failed += 1
            print(f"FAIL tools: {names}")

        usb_is("Bus 1 Device 2: ID 303a:1001 Espressif\n")
        e, t = call("badge_status")
        check("status debug", e, False, t, "USB: debug")
        e, t = call("appfs_list", holder="a")
        check("list needs badgelink mode", e, True, t, "not in BadgeLink mode")

        usb_is("Bus 1 Device 3: ID 16d0:0f9a MCS Tanmatsu\n")
        e, t = call("appfs_install", holder="a", file=bin_of(2), slug="com.example.old")
        check("install needs claim", e, True, t, "claim the badge first")
        e, t = call("badge_claim", holder="a", purpose="test")
        check("claim", e, False, t, "claimed by a")
        e, t = call("badge_claim", holder="b", purpose="other")
        check("second claim refused", e, True, t, "held by a")
        e, t = call("appfs_list", holder="b")
        check("other session cannot use badgelink", e, True, t, "held by a")
        e, t = call("appfs_list", holder="a")
        check("list", e, False, t, "12 pages of 64K free")

        before = calls().count("upload")
        e, t = call("appfs_install", holder="a", file=bin_of(51), slug="x")
        check("over 50 pages", e, True, t, "at most 50")
        e, t = call("appfs_install", holder="a", file=bin_of(40), slug="com.example.new")
        check("no room", e, True, t, "short")
        if calls().count("upload") != before:
            failed += 1
            print("FAIL: an upload ran although the app did not fit")
        e, t = call("appfs_install", holder="a", file=bin_of(30), slug="com.example.old", title="Old", version=2)
        check("fits with the old copy's pages", e, False, t, "installed com.example.old")
        e, t = call("fs_upload", holder="b", badge_file="/sd/x", host_file=bin_of(1))
        check("upload needs own claim", e, True, t, "claim the badge first")
        e, t = call("fs_upload", holder="a", badge_file="/sd/other/save.dat", host_file=bin_of(1))
        check("SD outside claimed folders", e, True, t, "outside the SD folders")
        e, t = call("badge_claim", holder="a", purpose="test", sd_folders=["/sd/game"])
        check("claim with folder", e, False, t, "/sd/game")
        e, t = call("fs_upload", holder="a", badge_file="/sd/game/../other/x", host_file=bin_of(1))
        check("no escape with ..", e, True, t, "outside the SD folders")
        e, t = call("fs_upload", holder="a", badge_file="/sd/game/data.bin", host_file=bin_of(1))
        check("SD inside claimed folder", e, False, t, "/sd/game/data.bin")
        e, t = call("badge_claim", holder="a", purpose="test", sd_folders=["/sd"])
        check("whole card refused", e, True, t, "folders under /sd")
        e, t = call("fs_upload", holder="b", badge_file="/int/test.txt", host_file=bin_of(1))
        check("/int blocked while another holds", e, True, t, "held by a")

        e, t = call("badge_release", holder="b")
        check("release by other refused", e, True, t, "not yours")
        e, t = call("badge_release", holder="a")
        check("release", e, False, t, "released")
        e, t = call("badge_status")
        check("free again", e, False, t, "claim: free")
        e, t = call("appfs_list", holder="b")
        check("list when free", e, False, t, "pages of 64K free")
        e, t = call("fs_upload", badge_file="/int/test.txt", host_file=bin_of(1))
        check("/int free without claim", e, False, t, "/int/test.txt")
        e, t = call("fs_upload", badge_file="/flash/x", host_file=bin_of(1))
        check("other roots refused", e, True, t, "write under /int")

    total = 26
    print(f"{total - failed}/{total} passed" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
