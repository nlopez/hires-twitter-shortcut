# HiRes Twitter shortcut

Apple Shortcut that downloads media from tweets at the highest quality, on
iPhone, iPad, and Mac. Based on gluebyte's HiRes Twitter v5.7.9
(https://routinehub.co/shortcut/7912/).

## Install

Download `HiRes Twitter.shortcut` from the latest release and open it.
The shortcut checks this repository's `VERSION` file once a day and offers
newer releases.

## macOS

Upstream needs Scriptable to look up tweets and a-Shell mini to run ffmpeg,
both iOS-only. Here, each of those steps checks whether it is running on a Mac.
If so, it uses "Run Shell Script" instead; otherwise it runs the original step.

- Needs `node` and `ffmpeg` (`brew install node ffmpeg`) and Shortcuts'
  Settings → Advanced → Allow Running Scripts.
- Public tweets only. Logging in is not supported on the Mac.
- Temporary files go in `iCloud Drive/Shortcuts/HiRes Twitter.nosync`, which
  iCloud does not sync. The lookup script's state goes in
  `~/Library/Application Support/HiRes Twitter`.

## Source

`HiRes Twitter.plist` is generated; don't edit it by hand. `scripts/generate.py`
builds it from the upstream export in `upstream/`:

1. `repoint_updates.py` points the update check and download at this repository.
2. `add_macos.py` adds the Mac branches, using the scripts in `mac/`.
3. `explicit_states.py` gives the shortcut's state machines named states.
   See `docs/state-machines.md`.

Each step finds actions by content and fails if upstream changes them.

## Build and release

```sh
scripts/generate.py
./scripts/build.sh
open "build/HiRes Twitter.shortcut"
```

To release, bump `VERSION`, regenerate, commit, push, and run `scripts/release.sh`.
