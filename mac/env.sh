# Shared prelude for the shortcut's macOS "Run Shell Script" actions.
export PATH="$HOME/.local/state/nix/profiles/dotfiles/bin:$HOME/.nix-profile/bin:/run/current-system/sw/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
# Work folder the shortcut reaches as iCloud Drive/Shortcuts/HiRes Twitter.nosync.
# iCloud Drive does not sync names ending in .nosync, so temporary videos stay local.
D="$HOME/Library/Mobile Documents/iCloud~is~workflow~my~workflows/Documents/HiRes Twitter.nosync"
export HIRES_STATE_DIR="$HOME/Library/Application Support/HiRes Twitter"
mkdir -p "$D"
