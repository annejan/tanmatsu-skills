#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
#
# Collect what Tanmatsu sessions learned, for the skills.
#
#   tools/harvest-lessons.sh            print lessons not harvested yet
#   tools/harvest-lessons.sh --mark     record the last printed ones as harvested
#   tools/harvest-lessons.sh --count    print only how many are new
#   tools/harvest-lessons.sh --notify   desktop notification if any are new
#
# A port session writes a section "## Lessons for the skill" in the NOTES.md
# at its repository root (the port-game skill asks for it), one bullet per
# lesson: the fact, its source (file:line or commit), whether it was seen on
# the badge, and the skill file it belongs in. This script reads that
# section from every $TANMATSU_PROJECTS/*/NOTES.md (default ~/Projects) and
# prints the bullets it has not seen, by project. Nothing is sent anywhere.
# A bullet is identified by its text, not by its project: an edited bullet
# counts as new, and the same bullet in a copied checkout does not. --mark
# records what the last plain run printed, so a bullet written after that
# run stays new.
set -eu
projects="${TANMATSU_PROJECTS:-$HOME/Projects}"
state="${XDG_STATE_HOME:-$HOME/.local/state}/tanmatsu-skills/harvested"
mkdir -p "$(dirname "$state")"
touch "$state"
pending="$state.pending"
mode="${1:-}"

new=$(mktemp)
trap 'rm -f "$new"' EXIT
for notes in "$projects"/*/NOTES.md; do
    [[ -f "$notes" ]] || continue
    project=$(basename "$(dirname "$notes")")
    # The section runs from its heading (level 2 or 3) to the next heading of
    # the same level or a higher one, outside code blocks.
    awk '/^```/{c=!c} /^#+ /&& !c {n=index($0," ")-1; if ($0 ~ /^###? +Lessons for the skill/) {f=n; next} if (f && n<=f) f=0} f' "$notes" |
    awk '/^[-*] /{if (b) print b; b=$0; next} /^[[:space:]]+[^[:space:]]/ && b {sub(/^[[:space:]]+/, " "); b=b $0; next} {if (b) print b; b=""} END{if (b) print b}' |
    while IFS= read -r bullet; do
        key=$(printf '%s' "$bullet" | sha256sum | cut -c1-16)
        grep -qx "$key" "$state" || grep -q "^$key" "$new" || printf '%s\t%s\t%s\n' "$key" "$project" "$bullet" >> "$new"
    done
done

count=$(wc -l < "$new")
case "$mode" in
    --count) echo "$count" ;;
    --notify)
        if (( count > 0 )); then
            notify-send "Tanmatsu skills" "$count new lessons in NOTES.md files: run /harvest-lessons in ~/Projects/tanmatsu-skills" 2>/dev/null || true
        fi ;;
    --mark)
        if [[ ! -s "$pending" ]]; then echo "harvest-lessons: nothing printed to mark; run without --mark first"; exit 0; fi
        marked=$(wc -l < "$pending")
        cat "$pending" >> "$state"
        rm -f "$pending"
        echo "harvest-lessons: $marked marked as harvested" ;;
    "")
        cut -f1 "$new" | sort -u > "$pending"
        if (( count == 0 )); then echo "harvest-lessons: nothing new"; exit 0; fi
        cut -f2- "$new" | awk -F'\t' '$1 != p {print "\n## " $1; p=$1} {print $2}'
        echo; echo "harvest-lessons: $count new; run with --mark once they are in the skills" ;;
    *) echo "usage: $0 [--mark | --count | --notify]" >&2; exit 2 ;;
esac
