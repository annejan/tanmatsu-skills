#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Check after a build that the app can start: is there room for ESP-IDF's DMA pool?

    check-dma-pool.py <application.elf> [--sdkconfig FILE | --reserve BYTES] [--spare BYTES]
    check-dma-pool.py --limit BYTES     the smallest high heap for a pool of BYTES

At start ESP-IDF takes CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL bytes of internal
memory as a pool for DMA, and calls abort() when it cannot: the app goes back
to the launcher before app_main(), without a log. The pool must come out of
one free block. The loop in esp_psram_extram_reserve_dma_pool() that should
join smaller blocks does not work on the ESP32-P4: it asks for the size that
heap_caps_get_largest_free_block() gives, but a block for DMA is aligned to
64 bytes, and with that addition the heap looks one size class higher.

The one large block is the heap behind the static data in the high part of the
internal memory. This script calculates its free block from _heap_start_high,
as multi_heap.c and tlsf.c of ESP-IDF 6.0.2 do. It does not count on the low
heap, because the stacks of the first tasks are in there.

Exit: 0 good, 1 no room or less than --spare bytes for growth, 2 cannot tell.
For the ESP32-P4 before revision 3 (CONFIG_ESP32P4_SELECTS_REV_LESS_V3).
"""
import argparse
import json
import pathlib
import struct
import sys

HIGH_END = 0x4FFC0000  # SOC_DRAM_HIGH; the L2 cache takes the end of it
CACHE_LINE = 64        # L1 data cache: the alignment of MALLOC_CAP_DMA
HEAP_T = 20            # multi_heap.c, heap_t
CONTROL_T = 36         # tlsf_control_functions.h, control_t
BLOCK_HEADER_T = 16
POOL_OVERHEAD = 8


def up(value, step):
    return (value + step - 1) // step * step


def heap(region):
    """The free block of a new heap of this size, and log2 of its size classes per power of two."""
    size = region - HEAP_T
    log2 = 3 if size <= 16 * 1024 else 4 if size <= 256 * 1024 else 5
    lists = size.bit_length() - (log2 + 2) + 1
    control = CONTROL_T + 4 * lists + 4 * (lists << log2)
    return (size - control - POOL_OVERHEAD) & ~3, log2


def needed(pool, log2):
    """The free block that heap_caps_malloc(pool, MALLOC_CAP_DMA) wants to see."""
    size = up(up(pool, CACHE_LINE) + CACHE_LINE + BLOCK_HEADER_T, CACHE_LINE)
    return up(size, 1 << (size.bit_length() - 1 - log2))


def fits(region, pool):
    block, log2 = heap(region)
    return block >= needed(pool, log2)


def limit(pool):
    region = up(pool, 16)
    while not fits(region, pool):
        region += 16
    return region


def symbols(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x01\x01":
        cannot(f"{path}: not a 32-bit ELF file")
    offset, = struct.unpack_from("<I", data, 32)
    entry, count = struct.unpack_from("<HH", data, 46)
    sections = [struct.unpack_from("<10I", data, offset + i * entry) for i in range(count)]
    found = {}
    for section in sections:
        if section[1] != 2:  # SHT_SYMTAB
            continue
        names = sections[section[6]][4]
        for at in range(section[4], section[4] + section[5], 16):
            name, value = struct.unpack_from("<II", data, at)
            start = names + name
            found[data[start:data.index(b"\0", start)].decode("latin-1")] = value
    return found


def settings(path):
    """The settings without CONFIG_, from sdkconfig.json or an sdkconfig file."""
    text = path.read_text()
    if path.suffix == ".json":
        return json.loads(text)
    pairs = (line[7:].split("=", 1) for line in text.splitlines() if line.startswith("CONFIG_"))
    return {key: value.strip('"') for key, value in pairs}


def cannot(message):
    print(f"DMA pool: {message}", file=sys.stderr)
    sys.exit(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("elf", nargs="?", type=pathlib.Path)
    parser.add_argument("--sdkconfig", type=pathlib.Path, help="default: config/sdkconfig.json beside the ELF file")
    parser.add_argument("--reserve", type=int, help="the size of the pool, in place of the one in sdkconfig")
    parser.add_argument("--spare", type=int, default=8192, help="room for growth that must be left (default 8192)")
    parser.add_argument("--limit", type=int, metavar="BYTES")
    args = parser.parse_args()
    if args.limit:
        print(limit(args.limit))
        return 0
    if not args.elf:
        parser.error("an ELF file is needed")

    config = args.sdkconfig or args.elf.parent / "config" / "sdkconfig.json"
    if not config.is_file():
        cannot(f"{config} is not there; use --sdkconfig")
    values = settings(config)
    if not values.get("ESP32P4_SELECTS_REV_LESS_V3"):
        cannot("only for the ESP32-P4 before revision 3")
    for key in ("HEAP_POISONING_LIGHT", "HEAP_POISONING_COMPREHENSIVE", "HEAP_TASK_TRACKING", "HEAP_TLSF_USE_ROM_IMPL"):
        if values.get(key):
            cannot(f"CONFIG_{key} changes the heap, which this script does not know")
    pool = args.reserve if args.reserve is not None else int(values.get("SPIRAM_MALLOC_RESERVE_INTERNAL", 0))
    if not pool:
        print("DMA pool: none, nothing to check")
        return 0
    start = symbols(args.elf).get("_heap_start_high")
    if start is None:
        cannot(f"{args.elf} has no _heap_start_high")

    region = HIGH_END - int(str(values["CACHE_L2_CACHE_SIZE"]), 0) - start
    room = region - limit(pool)
    print(f"DMA pool: {pool} bytes; high heap {region} bytes from {start:#x}, the pool needs {limit(pool)}: "
          f"{room} bytes to spare", flush=True)
    if room >= args.spare:
        return 0
    if room < 0:
        print("DMA pool: THE APP CANNOT START, ESP-IDF aborts before app_main().", file=sys.stderr)
    else:
        print(f"DMA pool: TOO CLOSE, {args.spare} bytes to spare are wanted.", file=sys.stderr)
    print("Make CONFIG_SPIRAM_MALLOC_RESERVE_INTERNAL smaller, or move static data to PSRAM.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
