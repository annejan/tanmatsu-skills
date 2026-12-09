#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
#
# Does an app fit in AppFS? Answer before `make install`, because an upload
# that fails for lack of room has already deleted the installed app with
# that slug.
#
#   appfs-fit.sh <app.bin> [slug] [badgelink.sh]
#
# Asks the badge (badgelink, so the launcher must be in BadgeLink mode and
# nobody else may be using the badge) for `appfs usage` and `appfs list`.
# AppFS hands out whole 64K pages, and the bootloader starts an app of at
# most 50 pages (3200K). The pages of an installed app with the same slug
# count as free, because the upload deletes it first. `appfs list` gives
# sizes in K, so a page count from it can be one page off for each app;
# the free room comes from `appfs usage`.
set -eu
bin="${1:?usage: appfs-fit.sh <app.bin> [slug] [badgelink.sh]}"
slug="${2:-}"
bl="${3:-badgelink/tools/badgelink.sh}"
[[ -x "$bl" ]] || { echo "appfs-fit: no $bl; give the path to badgelink.sh" >&2; exit 2; }
lsusb 2>/dev/null | grep -q '16d0:0f9a' || { echo "appfs-fit: no badge in BadgeLink mode (lsusb shows no 16d0:0f9a)" >&2; exit 2; }

page=65536
size=$(stat -c %s "$bin")
need=$(( (size + page - 1) / page ))

usage=$("$bl" appfs usage)
used_k=$(sed -n 's/^Usage: \([0-9]*\)K \/ \([0-9]*\)K.*/\1/p' <<<"$usage")
total_k=$(sed -n 's/^Usage: \([0-9]*\)K \/ \([0-9]*\)K.*/\2/p' <<<"$usage")
[[ -n "$used_k" && -n "$total_k" ]] || { echo "appfs-fit: cannot read: $usage" >&2; exit 2; }
free=$(( (total_k - used_k) / 64 ))

old=0
if [[ -n "$slug" ]]; then
    old_k=$("$bl" appfs list | awk -v s="$slug" '$1 == s { sub(/K$/, "", $NF); print $NF }')
    [[ -n "$old_k" ]] && old=$(( (old_k + 63) / 64 ))
fi

echo "app:   $size bytes = $need pages of 64K (at most 50 start)"
echo "AppFS: ${used_k}K of ${total_k}K used, $free pages free${slug:+, plus $old of $slug}"
if (( need > 50 )); then
    echo "NO: over 50 pages, the bootloader cannot start it (black screen before app_main)"
    exit 1
fi
if (( need > free + old )); then
    echo "NO: $(( need - free - old )) pages short. Ask the human which app to delete (appfs list), and tell the other sessions"
    exit 1
fi
echo "yes: $(( free + old - need )) pages to spare"
