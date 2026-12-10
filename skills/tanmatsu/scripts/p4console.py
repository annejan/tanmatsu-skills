#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Read the Tanmatsu's ESP32-P4 console, and only that one.

    p4console.py [--seconds N] [--out FILE] [--send LINE]

The tty comes from p4port.sh, next to this script, run in the current
directory (the app's project directory, where `p4port.sh --learn` stored
the P4's USB port). Without an answer from p4port.sh nothing is opened:
the other 303a:1001 tty on a badge can be the ESP32-C6. Reading a console
is fine, but a DTR/RTS toggle (a monitor's reset, esptool) resets the chip
on the other end, so know which tty is which.

DTR and RTS are cleared before the port opens, so opening it does not reset
the P4. Text only: --send writes one line (for example BADGELINK, which
puts a launcher in debug mode back in BadgeLink mode). This script never
flashes anything. Never point esptool or a flash at the port either.

Needs pyserial: badgelink's tools/.venv has it
(badgelink/tools/.venv/bin/python p4console.py ...).
"""
import argparse
import os
import subprocess
import sys
import time

try:
    import serial
except ImportError:
    sys.exit("p4console: needs pyserial; run it with badgelink/tools/.venv/bin/python")


def p4_tty():
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p4port.sh")
    result = subprocess.run([script], capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip():
        sys.stderr.write(result.stderr)
        sys.exit("p4console: the P4's console is not identified; nothing was opened")
    return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description="Read the Tanmatsu's P4 console")
    parser.add_argument("--seconds", type=float, default=10, help="how long to read (default 10)")
    parser.add_argument("--out", help="also write what was read to this file")
    parser.add_argument("--send", help="send this line first, then read")
    args = parser.parse_args()

    tty = p4_tty()
    port = serial.Serial()
    port.port = tty
    port.baudrate = 115200
    port.timeout = 0.2
    port.dtr = False
    port.rts = False
    port.open()
    out = open(args.out, "wb") if args.out else None
    try:
        if args.send:
            port.write(args.send.encode() + b"\n")
            port.flush()
        end = time.monotonic() + args.seconds
        while time.monotonic() < end:
            data = port.read(4096)
            if data:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
                if out:
                    out.write(data)
    finally:
        port.close()
        if out:
            out.close()


if __name__ == "__main__":
    main()
