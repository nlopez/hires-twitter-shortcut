"""Adds macOS branches to the upstream HiRes Twitter shortcut.

Each iOS-only step (Scriptable, a-Shell mini, app launches, and the loops that
wait for a-Shell) is wrapped in "If Device Type is Mac ... Otherwise <original>
End If". The Mac branch uses "Run Shell Script" actions built from the files in
mac/. iOS runs the original actions.

The action indexes below match upstream v5.7.9. Each edit asserts what it
expects to find, so a different upstream version fails loudly instead of being
patched in the wrong place.
"""

from wf import (
    ASHELL, CONDITIONAL, MAC, OPENAPP, REPEAT_COUNT, SCRIPTABLE, action, attachment, block_end,
    clone, ident, new_uuid, output, params, parts_of, token_string,
)

DEVICE_VAR = "hiresDevice"


def device_type_text():
    """Stores Device Type as text. Comparing the Device Type property directly
    with "is Mac" never matches, but comparing this text does."""
    t = action(
        "is.workflow.actions.gettext",
        UUID=new_uuid(),
        WFTextActionText=token_string({
            "Type": "DeviceDetails",
            "Aggrandizements": [{"Type": "WFPropertyVariableAggrandizement", "PropertyName": "Device Type"}],
        }),
    )
    store = action("is.workflow.actions.setvariable", WFVariableName=DEVICE_VAR, WFInput=attachment(output(t, "Text")))
    return [t, store]


def if_mac(group):
    return action(
        CONDITIONAL,
        GroupingIdentifier=group,
        WFControlFlowMode=0,
        WFCondition=4,
        WFConditionalActionString="Mac",
        WFInput={
            "Type": "Variable",
            "Variable": attachment({
                "Type": "Variable",
                "VariableName": DEVICE_VAR,
                "Aggrandizements": [{"Type": "WFCoercionVariableAggrandizement", "CoercionItemClass": "WFStringContentItem"}],
            }),
        },
    )


def run_shell(script, stdin=None):
    p = {"UUID": new_uuid(), "Script": script, "Shell": "/bin/bash", "InputMode": "to stdin"}
    if stdin is not None:
        p["Input"] = stdin
    return action("is.workflow.actions.runshellscript", **p)


def src(name):
    return (MAC / name).read_text()


def shell_with_prelude(*parts):
    return run_shell(token_string(src("env.sh"), *parts))


def ashell_mac(command_action, name):
    """Mac stand-in for an a-Shell command whose text is the output of command_action."""
    return run_shell(token_string(src("env.sh") + src("ashell.sh")), stdin=attachment(output(command_action, name)))


class Shortcut:
    def __init__(self, actions):
        self.a = actions

    def expect(self, i, ident_, contains=None):
        got = ident(self.a[i])
        assert got == ident_, f"action {i}: expected {ident_}, found {got}"
        if contains is not None:
            assert contains in repr(params(self.a[i])), f"action {i}: expected {contains!r} in parameters"

    def expect_block(self, start, end):
        assert block_end(self.a, start) == end, f"block at {start} does not end at {end}"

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
            last = params(original[-1])
            end_params["UUID"] = last["UUID"]
            last["UUID"] = new_uuid()
        else:
            end_params["UUID"] = new_uuid()
        self.a[start:end] = (
            [if_mac(group)]
            + mac_actions
            + [action(CONDITIONAL, GroupingIdentifier=group, WFControlFlowMode=1)]
            + original
            + [action(CONDITIONAL, **end_params)]
        )


def transform(wf):
    sc = Shortcut(wf["WFWorkflowActions"])
    a = sc.a

    # Edits run from the bottom up so earlier indexes stay valid.

    # Photos has a different bundle ID on macOS.
    sc.expect(759, OPENAPP, "com.apple.mobileslideshow")
    photos = clone(a[759])
    params(photos).update(
        WFAppIdentifier="com.apple.Photos",
        WFSelectedApp={"BundleIdentifier": "com.apple.Photos", "Name": "Photos", "TeamIdentifier": "0000000000"},
    )
    sc.wrap(759, 760, [photos])

    # Menu: Scriptable lists logged-in accounts. The Mac version is guest-only,
    # so it returns an empty dictionary. The next actions read [wait] and
    # [accounts] from it, and an empty branch would hand them an unrelated value.
    sc.expect(718, SCRIPTABLE, "account/multi/list.json")
    no_accounts = action(
        "is.workflow.actions.dictionary",
        UUID=new_uuid(),
        WFItems={"Value": {"WFDictionaryFieldValueItems": []}, "WFSerializationType": "WFDictionaryFieldValue"},
    )
    sc.wrap(718, 719, [no_accounts], keep_output=True)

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
        rm = params(a[i])["command"][1]["Value"]
        sc.wrap(i, i + 1, [shell_with_prelude('cd "$D" && ', *parts_of(rm))])

    for i in (703, 580, 561):
        remove_pref(i)

    # Final cleanup of temporary files.
    sc.expect(505, ASHELL, "rm -f ~/Documents/tw_*")
    sc.wrap(505, 506, [shell_with_prelude('rm -f "$D"/tw_*')])

    # Setting the creation date on downloaded media. iOS runs it in a-Shell and,
    # for files over 400 MB, opens a-Shell and polls for its tw_done marker.
    # The Mac runs the same command once and waits for it to finish.
    sc.expect(474, "is.workflow.actions.gettext", "tw_done")
    sc.expect(475, CONDITIONAL, "'Magnitude': '400'")
    sc.expect_block(475, 491)
    sc.wrap(475, 492, [ashell_mac(a[474], "Text")])

    # GIF conversion. iOS launches a-Shell, polls for tw_begin, then polls for tw_done.
    sc.expect(389, "is.workflow.actions.text.replace")
    sc.expect(390, "is.workflow.actions.setvariable", "'loop'")
    sc.expect(391, REPEAT_COUNT)
    sc.expect_block(403, 414)
    sc.wrap(390, 415, [ashell_mac(a[389], "Updated Text")])
    sc.expect(379, OPENAPP, "a-Shell-mini")
    sc.wrap(379, 380, [])

    # Wait to Return waits for the user to come back from a-Shell.
    sc.expect(285, "is.workflow.actions.waittoreturn")
    sc.wrap(285, 286, [])

    # Long videos and Spaces from an HLS playlist. iOS launches a-Shell in a
    # loop until its tw_begin marker appears.
    sc.expect(274, "is.workflow.actions.gettext", "tw_begin")
    sc.expect(275, REPEAT_COUNT)
    sc.expect_block(275, 284)
    sc.wrap(275, 285, [ashell_mac(a[274], "Text")])

    # a-Shell's jsc/jsi segment downloader. On Mac, ffmpeg reads the playlist directly.
    sc.expect(272, "is.workflow.actions.gettext", "jsc --reset")
    sc.expect(270, "is.workflow.actions.gettext", "ffmpeg -v error -stats")
    sc.wrap(272, 273, [clone(a[270])], keep_output=True)

    sc.expect(267, OPENAPP, "a-Shell-mini")
    sc.wrap(267, 268, [])

    # Remuxing videos. iOS runs it in a-Shell and, for files over 400 MB, opens
    # a-Shell and polls for its tw_done marker.
    sc.expect(240, "is.workflow.actions.gettext", "tw_done")
    sc.expect(241, CONDITIONAL, "'Magnitude': '400'")
    sc.expect_block(241, 261)
    sc.wrap(241, 262, [ashell_mac(a[240], "Text")])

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
    script = parts_of(params(a[100])["script"]["Value"])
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
    name_pref = clone(a[79])
    save_pref = clone(a[49])
    params(save_pref).update(WFInput=attachment(output(name_pref, "Renamed Item")), WFFileDestinationPath="")
    sc.wrap(49, 50, [name_pref, save_pref])

    # Work folder: a-Shell's Documents on iOS, iCloud Drive/Shortcuts/HiRes Twitter.nosync on Mac.
    sc.expect(10, ASHELL, "echo $APPNAME")
    sc.expect(16, CONDITIONAL)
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
        WFFile=attachment(output(shortcuts_folder, "Folder")),
        WFGetFilePath="HiRes Twitter.nosync",
        WFShowFilePicker=False,
        WFFileErrorIfNotFound=True,
    )
    sc.wrap(10, 17, [shell_with_prelude('rm -f "$D"/tw_*'), shortcuts_folder, work_folder], keep_output=True)

    a[1:1] = device_type_text()
