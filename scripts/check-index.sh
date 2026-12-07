#!/usr/bin/env bash
# Copyright 2026 The osvbng Authors
# Licensed under the GNU Affero General Public License v3.0 or later.
# SPDX-License-Identifier: AGPL-3.0-or-later

# Every ADR file has a row in README.md, every indexed ADR and design
# doc exists, and nothing carries the characters the style rule bans.

set -euo pipefail
cd "$(dirname "$0")/.."

fail=0
for f in decisions/[0-9]*.md; do
  base=$(basename "$f")
  [ "${base%%-*}" = "0000" ] && continue
  grep -q "decisions/$base" README.md || { echo "missing index row for $base"; fail=1; }
done
while IFS= read -r ref; do
  [ -f "$ref" ] || { echo "index references missing file $ref"; fail=1; }
done < <(grep -o '\(decisions\|design\|research\)/[0-9a-z./_-]*\.md' README.md | sort -u)
if grep -rn -P '[\x{2013}\x{2014}\x{2192}\x{2190}\x{2713}\x{2714}]|[\x{1F300}-\x{1FAFF}]' --include='*.md' decisions design README.md CLAUDE.md todo.md 2>/dev/null; then
  echo "banned characters above (em dash, en dash, arrows, emoji)"
  fail=1
fi
exit $fail
