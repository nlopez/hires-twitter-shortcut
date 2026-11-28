# State machines in HiRes Twitter

`scripts/explicit_states.py` gives each of these a named variable with fixed
values, or documents it in a comment action where it happens.

## Main loop: `$state`

The shortcut runs a "Repeat 20 times" loop. Each pass acts on `$state`.

```mermaid
stateDiagram-v2
    [*] --> download: tweet URL
    [*] --> menu: no tweet URL
    [*] --> settings: no save option enabled
    menu --> settings
    menu --> account
    menu --> getlink
    menu --> contact
    menu --> contact2
    menu --> quit
    settings --> download: Back, with tweet URL
    settings --> menu: Back, no tweet URL
    download --> quit: media handled
    download --> account: login required
    account --> [*]: opens login page
    getlink --> [*]: runs again with clipboard URL
    contact --> [*]
    contact2 --> [*]
    quit --> [*]
```

| State | What happens |
| --- | --- |
| `menu` | Shows the main menu. The chosen label maps to a state ID. |
| `download` | Looks up the tweet, downloads, and saves the media. Sets `quit` first, or `account` on a login error. |
| `settings` | Settings menu, looping while `$settingsMenuOpen` is true. |
| `account` | Opens the x.com login page (iOS) or explains that login isn't available (Mac), then stops. |
| `getlink` | Runs the shortcut again with a tweet URL from the clipboard. |
| `contact`, `contact2` | Opens a web page and stops. |
| `quit` | No further work. The remaining passes do nothing. |

## Foreground app: `$foreground`

Before showing Quick Look, a menu, or the share sheet on iOS 17.1 to 17.3, the
shortcut switches apps.

| From | Action | To |
| --- | --- | --- |
| `x` (initial) | Return to the Home Screen | `away` |
| `away` | Open X | `x` |
| any | Open a-Shell | `away` |

## a-Shell handoff: `$handoffMarker`

When a command may run longer than an App Intent allows, iOS opens a-Shell and
runs the command there. The command touches `tw_begin<random>` when it starts
and `tw_done<random>` when it finishes. The shortcut polls a-Shell's folder
every half second, and `$handoffMarker` stays empty until the marker file
appears. The Mac runs the command directly and skips the polling.

## GIF quality menu: `$gifMenuOpen`

The menu stays open while `$gifMenuOpen` is true. "Quick Look both" previews
both GIFs and shows the menu again. Any other choice closes it.

## State that persists across runs

Scriptable's `twitter.json` (on the Mac, `~/Library/Application Support/HiRes Twitter/twitter.json`):

| Key | Meaning |
| --- | --- |
| `wait` | Login cooldown. Set to now + 9 s after opening the login page. While it is in the future, the lookup returns `{wait: seconds}`, and the shortcut sleeps, then runs itself again with the same URL. |
| `enupdate` | Time of the last update check. Checks run at most every 22 hours. |

The shortcut's preferences file, `HiRes Tweet.txt`, stores `selection` (one
digit per option) and `prefversion`. Older versions migrate one step at a time:

| Step | Change |
| --- | --- |
| v1 → v2 | Inserts an option (default 2) before the last three. |
| v2 → v3 | Inserts GIF quality as option 2 (default 3, ask). |
| v3 → v4 | Inserts Media Date before the last option (default 2, off). |
| v4 → v5 | Media Date 2 (off) becomes 3 (ask). |

A file newer than the shortcut asks you to update and stops.
