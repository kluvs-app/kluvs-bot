#!/bin/bash
# Releases the bot: tests develop, bumps the version, merges to main, tags and pushes.
# The tag starts .github/workflows/release.yml, which creates the GitHub Release.
# Usage: ./tools/release-process.sh <version>

set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${1:-}"
BRANCH="release/$VERSION"

fail() {
  echo "Error: $1" >&2
  exit 1
}

[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Usage: $0 <version>, such as 1.2.0"
git diff-index --quiet HEAD -- || fail "You have uncommitted changes."

echo "1. Updating main and develop..."
git fetch --tags origin
! git show-ref --verify --quiet "refs/tags/$VERSION" || fail "Tag $VERSION already exists."
! git show-ref --verify --quiet "refs/heads/$BRANCH" || fail "Branch $BRANCH already exists."
for base in main develop; do
  git checkout "$base"
  git merge --ff-only "origin/$base"
  [ "$(git rev-parse HEAD)" = "$(git rev-parse "origin/$base")" ] || fail "$base has commits that aren't on GitHub."
done

echo "2. Running tests..."
make test

echo "3. Setting the version to $VERSION..."
git checkout -b "$BRANCH"
sed -i.bak "s/^__version__ = .*/__version__ = \"$VERSION\"/" version.py
rm version.py.bak
git diff --quiet || git commit -am "chore(release): bump version to $VERSION"

echo "4. Merging and tagging..."
git checkout main
git merge --no-ff -m "Merge $BRANCH into main" "$BRANCH"
git tag -a "$VERSION" -m "Release $VERSION"
git checkout develop
git merge --no-ff -m "Merge main into develop after release $VERSION" main

echo "5. Pushing..."
git push --atomic origin main develop "$VERSION"
git branch -d "$BRANCH"

echo "Released $VERSION. The GitHub Release will appear at https://github.com/kluvs-app/kluvs-bot/releases"
