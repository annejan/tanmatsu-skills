#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Read the Tanmatsu's ESP32-P4 console, and only that one.

    p4console.py [--seconds N] [--out FILE] [--send LINE]
                 [--until REGEX] [--grep REGEX]

--until stops at the first line that matches, so a run can be watched to
its end without a guess at its length: exit 0 when it was seen, 4 when the
time ran out first. --grep prints only the lines that match (the --until
line too); --out still gets everything.

The tty comes from p4port.sh, next to this script, run in the current
directory (the app's project directory, where `p4port.sh --learn` stored
the P4's USB port). Without an answer from p4port.sh nothing is opened:
the other 303a:1001 tty on a badge can be the ESP32-C6. Reading a console
is fine, but a DTR/RTS toggle (a monitor's reset, esptool) resets the chip
on the other end, so know which tty is which.

The port is opened with termios and no modem-line ioctl at all, so opening
it does not reset the P4. Do not "clear DTR and RTS" with pyserial for
this: pyserial clears DTR first and RTS second, and the moment between
them (DTR low, RTS high) is the reset request of the USB Serial/JTAG unit.
Seen on the badge, 2026-12-12: every open through pyserial with dtr=False
and rts=False gave rst:0x17 (CHIP_USB_UART_RESET); no ioctl, both lines
cleared in one ioctl, or RTS before DTR gave none.

Text only: --send writes one line (for example BADGELINK, which puts a
launcher in debug mode back in BadgeLink mode). This script never flashes
anything. Never point esptool or a flash at the port either.

Standard library only (Linux and macOS).
"""
import argparse
import os
import re
import select
import subprocess
import sys
import termios
import time


def p4_tty():
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p4port.sh")
    result = subprocess.run([script], capture_output=True, text=True)
    if result.returncode != 0 or not result.stdout.strip():
        sys.stderr.write(result.stderr)
        sys.exit("p4console: the P4's console is not identified; nothing was opened")
    return result.stdout.strip()


def open_quietly(tty):
    """Open the tty raw at 115200 8N1 and touch no modem line."""
    fd = os.open(tty, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    attrs = termios.tcgetattr(fd)
    attrs[0] = 0  # input: raw
    attrs[1] = 0  # output: raw
    # No HUPCL: closing must not drop the lines either. No hardware flow control.
    attrs[2] = (attrs[2] | termios.CLOCAL | termios.CREAD | termios.CS8) & ~(termios.HUPCL | termios.CRTSCTS)
    attrs[3] = 0  # no echo, no line editing
    attrs[4] = attrs[5] = termios.B115200
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return fd


def read_some(fd):
    """Up to 4096 bytes, or b"" after 0.2 s without any."""
    if not select.select([fd], [], [], 0.2)[0]:
        return b""
    try:
        return os.read(fd, 4096)
    except BlockingIOError:
        return b""


def main():
    parser = argparse.ArgumentParser(description="Read the Tanmatsu's P4 console")
    parser.add_argument("--seconds", type=float, default=10, help="how long to read (default 10)")
    parser.add_argument("--out", help="also write what was read to this file")
    parser.add_argument("--send", help="send this line first, then read")
    parser.add_argument("--until", help="stop at the first line that matches this regular expression")
    parser.add_argument("--grep", help="print only the lines that match this regular expression")
    args = parser.parse_args()
    try:
        until = re.compile(args.until.encode()) if args.until else None
        grep = re.compile(args.grep.encode()) if args.grep else None
    except re.error as e:
        sys.exit(f"p4console: bad regular expression: {e}")

    fd = open_quietly(p4_tty())
    out = open(args.out, "wb") if args.out else None
    try:
        if args.send:
            os.write(fd, args.send.encode() + b"\n")
        start = time.monotonic()
        end = start + args.seconds
        pending = b""
        seen = False
        while time.monotonic() < end and not seen:
            try:
                data = read_some(fd)
            except OSError:
                break  # the tty went away: the badge left debug mode or restarted
            if not data:
                continue
            if out:
                out.write(data)
            if not until and not grep:
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
                continue
            lines = (pending + data).split(b"\n")
            pending = lines.pop()
            for line in lines:
                hit = until is not None and until.search(line) is not None
                if hit or grep is None or grep.search(line):
                    sys.stdout.buffer.write(line + b"\n")
                if hit:
                    seen = True
                    break
            sys.stdout.buffer.flush()
        if not seen and pending and (grep is None or grep.search(pending)):
            sys.stdout.buffer.write(pending + b"\n")
            sys.stdout.buffer.flush()
    finally:
        os.close(fd)
        if out:
            out.close()
    if until:
        took = time.monotonic() - start
        if seen:
            sys.stderr.write(f"p4console: --until seen after {took:.0f} s\n")
        else:
            sys.stderr.write(f"p4console: --until not seen in {args.seconds:.0f} s\n")
            sys.exit(4)


if __name__ == "__main__":
    main()
