#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
#
# Check an app's metadata.json the way the app repository's CI does, before
# the tag and before the pull request.
#
#   check-metadata.sh <metadata.json> [app-repository checkout]
#
# 1. The rules that fail most often, with a plain message: the name and
#    description pattern (no commas, colons, apostrophes, quotes or non-ASCII),
#    their lengths, the targets, bsp_version.
# 2. The repository's own validator (.validator/validate.js, ajv against
#    schema.json, plus a check that every asset file exists). It needs
#    .validator/node_modules, which a git worktree does not have: give the
#    main checkout here, and the metadata path may be in a worktree.
#    The default checkout is ~/Projects/app-repository. Check the copy in
#    the app repository's folder for the app, where the asset files are.
set -eu
meta="$(readlink -f "${1:?usage: check-metadata.sh <metadata.json> [app-repository]}")"
repo="${2:-$HOME/Projects/app-repository}"

python3 -I - "$meta" <<'EOF'
import json, re, sys
path = sys.argv[1]
data = json.load(open(path))
pattern = re.compile(r"^[A-Za-z0-9_\- .!@#$%^&*()/\\]+$")
bad = []
for key, lo, hi in (("name", 3, 128), ("description", 1, 256)):
    value = data.get(key, "")
    if not pattern.match(value or ""):
        odd = sorted({c for c in value if not pattern.match(c)})
        bad.append(f"{key}: characters the validator rejects: {' '.join(repr(c) for c in odd) or '(empty)'}")
    if not lo <= len(value) <= hi:
        bad.append(f"{key}: {len(value)} characters, allowed {lo} to {hi}")
for i, app in enumerate(data.get("application", [])):
    targets = app.get("targets", [])
    if "tanmatsu" not in targets:
        bad.append(f"application[{i}]: targets {targets} lacks \"tanmatsu\"")
    if app.get("bsp_version") != 2:
        bad.append(f"application[{i}]: bsp_version is {app.get('bsp_version')!r}; an app on badge-bsp 2.x says 2, "
                   "and a Tanmatsu with the second panel will not install one below 2")
for line in bad:
    print("check-metadata: " + line)
sys.exit(1 if bad else 0)
EOF

if [[ -f "$repo/.validator/validate.js" && -d "$repo/.validator/node_modules" ]]; then
    (cd "$repo/.validator" && node validate.js "$meta") && echo "check-metadata: the app repository's validator passes"
else
    echo "check-metadata: no $repo/.validator with node_modules; run 'npm ci' in .validator of a main checkout (not a worktree), or give its path" >&2
    exit 2
fi
