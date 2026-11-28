#!/bin/sh
# Publishes the current build as a GitHub release. The tag comes from the
# version in the first line of VERSION, for example "2026-11-28 v5.7.9-mac.1".
set -eu
cd "$(dirname "$0")/.."
tag=$(head -1 VERSION | awk '{print $2}')
scripts/generate.py
git diff --quiet -- "HiRes Twitter.plist" || { echo "HiRes Twitter.plist is out of date; commit the regenerated file first" >&2; exit 1; }
./scripts/build.sh
gh release create "$tag" "build/HiRes Twitter.shortcut#HiRes Twitter.shortcut" --title "$tag" --notes "$(tail -n +2 VERSION)"
