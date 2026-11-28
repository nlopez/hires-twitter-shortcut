#!/usr/bin/env python3
"""Adds macOS branches to the upstream HiRes Twitter shortcut.

Each iOS-only action (Scriptable, a-Shell mini, and app launches) is wrapped in
"If Device Type is Mac ... Otherwise <original> End If". The Mac branch uses
"Run Shell Script" actions built from the files in mac/. iOS runs the original
actions unchanged.

Usage: scripts/add-macos.py <upstream.plist> <output.plist>

The action indexes below match upstream v5.7.9. Each edit asserts what it
expects to find, so applying this to a different upstream version fails loudly
instead of patching the wrong action.
"""

import copy
import plistlib
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC = ROOT / "mac"
OBJ = "￼"

ASHELL = "AsheKube.app.a-Shell-mini.ExecuteCommandIntent"
SCRIPTABLE = "dk.simonbs.Scriptable.RunScriptInlineIntent"
OPENAPP = "is.workflow.actions.openapp"


def new_uuid():
    return str(uuid.uuid4()).upper()


def u16len(s):
    return len(s.encode("utf-16-le")) // 2


def parts_of(token_string):
    """Splits a WFTextTokenString value into a list of str and attachment dicts."""
    s = token_string["string"]
    atts = {}
    for k, v in token_string.get("attachmentsByRange", {}).items():
        loc = int(k.strip("{}").split(",")[0])
        atts[loc] = v
    parts, buf, pos = [], "", 0
    for ch in s:
        if ch == OBJ and pos in atts:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(atts[pos])
        else:
            buf += ch
        pos += u16len(ch)
    if buf:
        parts.append(buf)
    return parts


def token_string(*parts):
    s, atts = "", {}
    for p in parts:
        if isinstance(p, str):
            s += p
        else:
            atts[f"{{{u16len(s)}, 1}}"] = p
            s += OBJ
    value = {"string": s}
    if atts:
        value["attachmentsByRange"] = atts
    return {"Value": value, "WFSerializationType": "WFTextTokenString"}


def action(ident, **params):
    return {"WFWorkflowActionIdentifier": ident, "WFWorkflowActionParameters": params}


DEVICE_VAR = "hiresDevice"


def device_type_text():
    """Stores Device Type as text. Comparing the Device Type property directly
    with "is Mac" never matches, but comparing this text does."""
    text = action(
        "is.workflow.actions.gettext",
        UUID=new_uuid(),
        WFTextActionText=token_string({
            "Type": "DeviceDetails",
            "Aggrandizements": [{"Type": "WFPropertyVariableAggrandizement", "PropertyName": "Device Type"}],
        }),
    )
    store = action(
        "is.workflow.actions.setvariable",
        WFVariableName=DEVICE_VAR,
        WFInput={
            "Value": {"Type": "ActionOutput", "OutputUUID": text["WFWorkflowActionParameters"]["UUID"], "OutputName": "Text"},
            "WFSerializationType": "WFTextTokenAttachment",
        },
    )
    return [text, store]


def if_mac(group):
    return action(
        "is.workflow.actions.conditional",
        GroupingIdentifier=group,
        WFControlFlowMode=0,
        WFCondition=4,
        WFConditionalActionString="Mac",
        WFInput={
            "Type": "Variable",
            "Variable": {
                "Value": {
                    "Type": "Variable",
                    "VariableName": DEVICE_VAR,
                    "Aggrandizements": [{"Type": "WFCoercionVariableAggrandizement", "CoercionItemClass": "WFStringContentItem"}],
                },
                "WFSerializationType": "WFTextTokenAttachment",
            },
        },
    )


def run_shell(script, stdin=None):
    params = {
        "UUID": new_uuid(),
        "Script": script,
        "Shell": "/bin/bash",
        "InputMode": "to stdin",
    }
    if stdin is not None:
        params["Input"] = stdin
    return action("is.workflow.actions.runshellscript", **params)


def src(name):
    return (MAC / name).read_text()


def shell_with_prelude(*parts):
    return run_shell(token_string(src("env.sh"), *parts))


def ashell_mac(stdin):
    """Mac stand-in for an a-Shell command whose text comes from a variable."""
    return run_shell(token_string(src("env.sh") + src("ashell.sh")), stdin=stdin)


class Shortcut:
    def __init__(self, actions):
        self.a = actions

    def expect(self, i, ident, contains=None):
        got = self.a[i]["WFWorkflowActionIdentifier"]
        assert got == ident, f"action {i}: expected {ident}, found {got}"
        if contains is not None:
            text = repr(self.a[i]["WFWorkflowActionParameters"])
            assert contains in text, f"action {i}: expected {contains!r} in parameters"

    def wrap(self, start, end, mac_actions, keep_output=False):
        """Wraps actions[start:end] as the Otherwise branch of an If Mac block.

        With keep_output, the End If takes over the UUID of the last wrapped
        action, so later references to that action's output read the If result,
        which is the output of whichever branch ran.
        """
        group = new_uuid()
        original = self.a[start:end]
        end_params = {"GroupingIdentifier": group, "WFControlFlowMode": 2}
        if keep_output:
            last = original[-1]["WFWorkflowActionParameters"]
            end_params["UUID"] = last["UUID"]
            last["UUID"] = new_uuid()
        else:
            end_params["UUID"] = new_uuid()
        block = (
            [if_mac(group)]
            + mac_actions
            + [action("is.workflow.actions.conditional", GroupingIdentifier=group, WFControlFlowMode=1)]
            + original
            + [action("is.workflow.actions.conditional", **end_params)]
        )
        self.a[start:end] = block


def var(name, key=None):
    v = {"Type": "Variable", "VariableName": name}
    if key:
        v["Aggrandizements"] = [{"Type": "WFDictionaryValueVariableAggrandizement", "DictionaryKey": key}]
    return v


def output_of(a, i, name):
    return {
        "Value": {"Type": "ActionOutput", "OutputUUID": a[i]["WFWorkflowActionParameters"]["UUID"], "OutputName": name},
        "WFSerializationType": "WFTextTokenAttachment",
    }


def main(src_path, dst_path):
    wf = plistlib.loads(Path(src_path).read_bytes())
    sc = Shortcut(wf["WFWorkflowActions"])
    a = sc.a

    # Edits run from the bottom up so earlier indexes stay valid.

    # Photos has a different bundle ID on macOS.
    sc.expect(759, OPENAPP, "com.apple.mobileslideshow")
    photos = copy.deepcopy(a[759])
    photos["WFWorkflowActionParameters"].update(
        WFAppIdentifier="com.apple.Photos",
        WFSelectedApp={"BundleIdentifier": "com.apple.Photos", "Name": "Photos", "TeamIdentifier": "0000000000"},
    )
    photos["WFWorkflowActionParameters"].pop("UUID", None)
    sc.wrap(759, 760, [photos])

    # Menu: Scriptable lists logged-in accounts. The Mac version is guest-only.
    sc.expect(718, SCRIPTABLE, "account/multi/list.json")
    sc.wrap(718, 719, [], keep_output=True)

    # Account switching needs Scriptable's web view login.
    sc.expect(713, SCRIPTABLE, "account/switch")
    sc.wrap(713, 714, [action(
        "is.workflow.actions.alert",
        WFAlertActionTitle="Not available on Mac",
        WFAlertActionMessage="The Mac version downloads public tweets only, without logging in.",
        WFAlertActionCancelButtonShown=False,
    )])

    # Deleting the preferences file before re-saving it.
    def remove_pref(i):
        sc.expect(i, ASHELL, "rm -f")
        rm = a[i]["WFWorkflowActionParameters"]["command"][1]["Value"]
        sc.wrap(i, i + 1, [shell_with_prelude('cd "$D" && ', *parts_of(rm))])

    for i in (703, 580, 561):
        remove_pref(i)

    # Final cleanup of temporary files.
    sc.expect(505, ASHELL, "rm -f ~/Documents/tw_*")
    sc.wrap(505, 506, [shell_with_prelude('rm -f "$D"/tw_*')])

    # Adding the creation date to large videos (opens a-Shell on iOS).
    sc.expect(480, OPENAPP, "a-Shell-mini")
    sc.expect(481, ASHELL)
    sc.wrap(480, 482, [ashell_mac(output_of(a, 474, "Text"))])

    # Adding the creation date to videos.
    sc.expect(476, ASHELL)
    sc.wrap(476, 477, [ashell_mac(output_of(a, 474, "Text"))])

    # GIF conversion. The command is the text from action 389.
    sc.expect(395, ASHELL, "dash -c")
    sc.wrap(395, 396, [ashell_mac(output_of(a, 389, "Updated Text"))])

    sc.expect(379, OPENAPP, "a-Shell-mini")
    sc.wrap(379, 380, [])

    # Wait to Return waits for the user to come back from a-Shell on iOS.
    sc.expect(285, "is.workflow.actions.waittoreturn")
    sc.wrap(285, 286, [])

    # Long videos and Spaces from an HLS playlist.
    sc.expect(279, ASHELL)
    sc.wrap(279, 280, [ashell_mac(output_of(a, 274, "Text"))])

    # a-Shell's jsc/jsi segment downloader. On Mac, ffmpeg reads the playlist directly.
    sc.expect(272, "is.workflow.actions.gettext", "jsc --reset")
    sc.expect(270, "is.workflow.actions.gettext", "ffmpeg -v error -stats")
    direct = copy.deepcopy(a[270])
    direct["WFWorkflowActionParameters"]["UUID"] = new_uuid()
    sc.wrap(272, 273, [direct], keep_output=True)

    sc.expect(267, OPENAPP, "a-Shell-mini")
    sc.wrap(267, 268, [])

    # Remuxing videos over 400 MB (opens a-Shell on iOS).
    sc.expect(246, OPENAPP, "a-Shell-mini")
    sc.expect(247, ASHELL)
    sc.wrap(246, 248, [ashell_mac(output_of(a, 240, "Text"))])

    # Remuxing videos.
    sc.expect(242, ASHELL)
    sc.wrap(242, 243, [ashell_mac(output_of(a, 240, "Text"))])

    for i in (203, 182, 159):
        remove_pref(i)

    # Logging in through Scriptable after a 403.
    sc.expect(122, SCRIPTABLE, "WebView.loadURL")
    sc.wrap(122, 123, [])

    # First-run path when Scriptable cannot write its preferences.
    sc.expect(104, OPENAPP, "Scriptable")
    sc.expect(105, OPENAPP, "Tweetie2")
    sc.wrap(104, 106, [])

    # Tweet lookup: the same script under Node.js with Scriptable shims.
    sc.expect(100, SCRIPTABLE, "TweetResultByRestId")
    script = parts_of(a[100]["WFWorkflowActionParameters"]["script"]["Value"])
    lookup = run_shell(token_string(
        src("env.sh") + src("tweet.sh") + src("scriptable-shim.js") + "(async () => {\n",
        *script,
        "\n})().then(o => process.stdout.write(JSON.stringify(o ?? {})),"
        " e => process.stdout.write(JSON.stringify({error: {message: String(e)}})))\nHIRES_JS\n",
    ))
    sc.wrap(100, 101, [lookup], keep_output=True)

    remove_pref(80)

    # First save of the default preferences. On macOS, saving a dictionary to
    # "HiRes Tweet.txt" writes "HiRes Tweet.json", which the next run does not
    # find. Naming the item first, as the other preference saves do, keeps ".txt".
    sc.expect(49, "is.workflow.actions.documentpicker.save", "'VariableName': 'pref'")
    sc.expect(79, "is.workflow.actions.setitemname", "'VariableName': 'pref'")
    name_pref = copy.deepcopy(a[79])
    name_pref["WFWorkflowActionParameters"]["UUID"] = new_uuid()
    save_pref = copy.deepcopy(a[49])
    save_pref["WFWorkflowActionParameters"].update(
        UUID=new_uuid(),
        WFInput=output_of([name_pref], 0, "Renamed Item"),
        WFFileDestinationPath="",
    )
    sc.wrap(49, 50, [name_pref, save_pref])

    # Work folder: a-Shell's Documents on iOS, iCloud Drive/Shortcuts/HiRes Twitter.nosync on Mac.
    sc.expect(10, ASHELL, "echo $APPNAME")
    sc.expect(16, "is.workflow.actions.conditional")
    shortcuts_folder = action(
        "is.workflow.actions.file",
        UUID=new_uuid(),
        WFFile={
            "displayName": "Shortcuts",
            "filename": "Documents",
            "fileLocation": {
                "WFFileLocationType": "Shortcuts",
                "appContainerBundleIdentifier": "com.apple.shortcuts",
                "fileProviderDomainID": "com.apple.CloudDocs.MobileDocumentsFileProvider",
                "relativeSubpath": "",
            },
        },
    )
    work_folder = action(
        "is.workflow.actions.documentpicker.open",
        UUID=new_uuid(),
        WFFile=output_of([shortcuts_folder], 0, "Folder"),
        WFGetFilePath="HiRes Twitter.nosync",
        WFShowFilePicker=False,
        WFFileErrorIfNotFound=True,
    )
    sc.wrap(10, 17, [
        shell_with_prelude('rm -f "$D"/tw_*'),
        shortcuts_folder,
        work_folder,
    ], keep_output=True)

    a[1:1] = device_type_text()

    Path(dst_path).write_bytes(plistlib.dumps(wf, fmt=plistlib.FMT_XML, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
