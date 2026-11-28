# HiRes Twitter shortcut

Apple Shortcut that downloads media from tweets at the highest quality.
Upstream: gluebyte's HiRes Twitter (v5.7.9), https://routinehub.co/user/gluebyte

`HiRes Twitter.plist` is the shortcut source as an XML plist, so changes diff cleanly.

## macOS

Upstream only works on iOS and iPadOS: it needs Scriptable to look up tweets and
a-Shell mini to run ffmpeg. This version wraps each of those actions in
"If Device Type is Mac". On a Mac it uses "Run Shell Script" actions instead.
iOS still runs the original actions.

- Requires `node` and `ffmpeg` on the Mac (`brew install node ffmpeg`).
- Downloads public tweets only, using a guest token. Logging in is not supported on the Mac.
- Temporary files go in `iCloud Drive/Shortcuts/HiRes Twitter.nosync`, which iCloud does not sync, and the
  lookup script's state goes in `~/Library/Application Support/HiRes Twitter`.

The Mac pieces live in `mac/`. `scripts/add-macos.py` applies them to an
upstream export:

```sh
scripts/add-macos.py upstream.plist "HiRes Twitter.plist"
```

## Build

```sh
./scripts/build.sh
open "build/HiRes Twitter.shortcut"
```
