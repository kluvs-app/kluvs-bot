#!/bin/bash
# Prints release notes from the conventional commits between two tags.
# Usage: ./tools/generate-changelog.sh <from-tag> <to-tag>

set -euo pipefail

COMMITS=$(git log --no-merges --format=%s "$1..$2" | grep -v "^chore(release)" || true)

section() {
  if [ -n "$2" ]; then
    printf '## %s\n\n%s\n\n' "$1" "$(sed -E 's/^(feat|fix)(\(([^)]+)\))?!?: /\3: /; s/^: //; s/^/- /' <<< "$2")"
  fi
}

section "Features" "$(grep -E '^feat(\(|!|:)' <<< "$COMMITS" || true)"
section "Bug fixes" "$(grep -E '^fix(\(|!|:)' <<< "$COMMITS" || true)"
section "Other changes" "$(grep -vE '^(feat|fix)(\(|!|:)' <<< "$COMMITS" || true)"
