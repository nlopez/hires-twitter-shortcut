#!/usr/bin/env python3
"""Builds "HiRes Twitter.plist" from the upstream export.

Usage: scripts/generate.py [upstream.plist]

Steps, in order:
  repoint_updates   update check and download point at this repository
  add_macos         macOS branches for the iOS-only actions
  explicit_states   explicit state variables and state machine documentation
"""

import plistlib
import sys

import add_macos
import explicit_states
import repoint_updates
from wf import ROOT, check

UPSTREAM = ROOT / "upstream" / "HiRes Twitter v5.7.9.plist"
OUTPUT = ROOT / "HiRes Twitter.plist"


def main(upstream=UPSTREAM):
    wf = plistlib.loads(open(upstream, "rb").read())
    for step in (repoint_updates, add_macos, explicit_states):
        step.transform(wf)
        check(wf["WFWorkflowActions"])
    OUTPUT.write_bytes(plistlib.dumps(wf, fmt=plistlib.FMT_XML, sort_keys=True))
    print(f"{OUTPUT.name}: {len(wf['WFWorkflowActions'])} actions")


if __name__ == "__main__":
    main(*sys.argv[1:])
