#!/bin/sh
# Builds a signed, importable .shortcut from the XML plist source.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
plutil -convert binary1 -o build/unsigned.shortcut "HiRes Twitter.plist"
shortcuts sign --mode anyone --input build/unsigned.shortcut --output "build/HiRes Twitter.shortcut"
echo "build/HiRes Twitter.shortcut"
