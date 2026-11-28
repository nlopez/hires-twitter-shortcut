"""Makes the shortcut's state machines explicit.

- The main loop's $command, which held menu labels and treated "unset" as
  "show the menu", becomes $state with fixed IDs and an explicit initial state.
- $switched, a 0/1 counter flipped with "1 - switched", becomes $foreground
  ("x" or "away"), the app the user is in.
- Loop flags get names that say what they track.
- $shell (never read) and an empty "If switched is 1" block are removed.
- The a-Shell handoff, the cross-run state in Scriptable's twitter.json, and
  the preference migrations are documented where they happen.

docs/state-machines.md describes each state machine.
"""

from wf import (
    CONDITIONAL, IS, OPENAPP, REPEAT_COUNT, SCRIPTABLE, action, attachment, block_end, clone, comment,
    find, find_one, if_block, ident, matches, new_uuid, output, params, parts_of, reads_var, rename_var,
    set_text_var, sets_var, token_string, var, walk,
)

STATES = ("menu", "download", "settings", "account", "getlink", "contact", "contact2", "quit")

DISPATCHER_DOC = """State machine: $state
menu      Show the main menu, then go to the chosen state. Initial state when there is no tweet URL.
download  Download the tweet's media. Initial state when there is a tweet URL. Leaves for quit, or account after a login error.
settings  Show the settings menu. Back goes to download if there is a tweet URL, otherwise menu.
account   Open the x.com login page and stop.
getlink   Run again with a tweet URL from the clipboard.
contact   Open the shortcut page.
contact2  Open the author's Bluesky page.
quit      Stop. The loop runs at most 20 times."""

FOREGROUND_DOC = """State machine: $foreground, the app the user is in
x     The app the shortcut was shared from (initial).
away  a-Shell or the Home Screen.
Opening a-Shell sets away. On iOS 17.1 to 17.3, before showing Quick Look, a menu, or the share sheet, the shortcut switches apps: from away it opens X, from x it goes to the Home Screen."""

HANDOFF_DOC = """a-Shell handoff ($handoffMarker)
The command touches tw_begin<random> when it starts and tw_done<random> when it finishes. The shortcut polls the a-Shell folder for those files every half second; $handoffMarker is empty until the file appears. The Mac runs the command directly and skips this."""

COOLDOWN_DOC = """Login cooldown
After opening the x.com login page, the login script stores wait = now + 9 s in Scriptable's twitter.json. While that time is in the future, the lookup returns {wait: seconds}; the shortcut sleeps that long and runs itself again with the same URL."""

JS_STATE_DOC = """// Persistent state in Scriptable's twitter.json:
//   wait      Login cooldown. The login scripts set it to now + 9 s after opening the
//             x.com login page. While it is in the future, this returns {wait: seconds}
//             and the shortcut sleeps, then runs itself again.
//   enupdate  Time of the last update check. Checks run at most every 22 hours.
"""

MIGRATIONS = [
    ("1", "Preferences v1 → v2: insert an option (default 2) before the last three."),
    ("3", "Preferences v2 → v3: insert GIF quality as option 2 (default 3, ask)."),
    ("4", "Preferences v3 → v4: insert Media Date before the last option (default 2, off)."),
    ("5", "Preferences v4 → v5: Media Date 2 (off) becomes 3 (ask)."),
]


def main_dict_key(ref):
    """DictionaryKey of a $mainDict[...] reference, or None."""
    if ref.get("Type") != "Variable" or ref.get("VariableName") != "mainDict":
        return None
    keys = [g["DictionaryKey"] for g in ref.get("Aggrandizements", []) if "DictionaryKey" in g]
    return keys[0] if keys else None


def explicit_dispatcher(a):
    # Assignments: $command ← $mainDict[label] becomes $state ← "id".
    for i in reversed(find(a, sets_var("command"), count=6)):
        ref = params(a[i])["WFInput"]["Value"]
        key = main_dict_key(ref)
        if key is None:
            continue  # the menu choice, handled below
        assert key in STATES, key
        a[i:i + 1] = set_text_var("state", key)

    # Conditions: $command is/is not $mainDict[label] becomes $state is/is not "id".
    for i, x in enumerate(a):
        p = params(x)
        if ident(x) != CONDITIONAL or "WFConditionalActionString" not in p or not reads_var(x, "command"):
            continue
        refs = list(p["WFConditionalActionString"]["Value"].get("attachmentsByRange", {}).values())
        assert len(refs) == 1, f"condition at {i}"
        key = main_dict_key(refs[0])
        assert key in STATES, key
        p["WFConditionalActionString"] = key
        p["WFInput"]["Variable"]["Value"] = var("state", coerce="WFStringContentItem")

    # The menu was shown for any state other than download, including "unset".
    menu = find_one(a, lambda x: ident(x) == CONDITIONAL and reads_var(x, "state") and params(x).get("WFConditionalActionString") == "download" and params(x)["WFCondition"] == 5)
    params(a[menu]).update(WFCondition=IS, WFConditionalActionString="menu")

    # Back from settings without a tweet URL stayed in settings and fell through to the menu.
    back = find(a, lambda x: ident(x) == "is.workflow.actions.gettext" and repr(params(x).get("WFTextActionText")) == repr(token_string("download")), count=2)[1]
    assert ident(a[back - 1]) == CONDITIONAL and "twurl" in repr(params(a[back - 1]))
    end = block_end(a, back - 1)
    a[end:end] = [action(CONDITIONAL, GroupingIdentifier=params(a[back - 1])["GroupingIdentifier"], WFControlFlowMode=1)] + set_text_var("state", "menu")

    # Menu choice: map the chosen label to its state ID.
    choose = find_one(a, sets_var("command"))
    chosen = params(a[choose])["WFInput"]["Value"]
    assert chosen.get("OutputName") == "Chosen Item"
    labels = action(
        "is.workflow.actions.dictionary",
        UUID=new_uuid(),
        WFItems={
            "Value": {"WFDictionaryFieldValueItems": [
                {"WFItemType": 0, "WFKey": token_string(var("mainDict", key=s)), "WFValue": token_string(s)}
                for s in ("contact", "contact2", "account", "settings", "getlink", "quit")
            ]},
            "WFSerializationType": "WFDictionaryFieldValue",
        },
    )
    lookup = action(
        "is.workflow.actions.getvalueforkey",
        UUID=new_uuid(),
        WFGetDictionaryValueType="Value",
        WFInput=attachment(output(labels, "Dictionary")),
        WFDictionaryKey=token_string(chosen),
    )
    a[choose:choose + 1] = [labels, lookup, action("is.workflow.actions.setvariable", WFVariableName="state", WFInput=attachment(output(lookup, "Dictionary Value")))]

    # Initial state, and documentation at the top of the loop.
    main_dict = find_one(a, sets_var("mainDict"))
    a[main_dict + 1:main_dict + 1] = set_text_var("state", "menu") + set_text_var("foreground", "x")
    # The main loop is the first "Repeat 20 times"; the other polls for a-Shell.
    loop = find(a, lambda x: ident(x) == REPEAT_COUNT and params(x).get("WFRepeatCount") == 20, count=2)[0]
    a[loop:loop] = [comment(DISPATCHER_DOC)]

    assert not any(reads_var(x, "command") or sets_var("command")(x) for x in a), "$command is still used"


def explicit_foreground(a):
    # Opening a-Shell: $switched ← 1 becomes $foreground ← "away".
    for i in reversed(find(a, sets_var("switched"), count=8)):
        p = params(a[i])
        if main_dict_key(p["WFInput"]["Value"]) == "1":
            a[i:i + 1] = set_text_var("foreground", "away")

    # Switching apps: switched ← 1 - switched; if switched is 1 go home, otherwise open X.
    for i in reversed(find(a, lambda x: ident(x) == "is.workflow.actions.math" and reads_var(x, "switched"), count=4)):
        assert sets_var("switched")(a[i + 1])
        cond = i + 2
        assert ident(a[cond]) == CONDITIONAL and reads_var(a[cond], "switched")
        end = block_end(a, cond)
        assert end == cond + 4
        home, open_x = a[cond + 1], a[cond + 3]
        assert ident(home) == "is.workflow.actions.returntohomescreen" and ident(open_x) == OPENAPP
        a[i:end + 1] = if_block(
            var("foreground", coerce="WFStringContentItem"), IS, "away",
            [clone(open_x)] + set_text_var("foreground", "x"),
            [clone(home)] + set_text_var("foreground", "away"),
        )

    # An "If switched is 1" with nothing inside.
    i = find_one(a, lambda x: ident(x) == CONDITIONAL and reads_var(x, "switched"))
    assert block_end(a, i) == i + 1
    del a[i:i + 2]

    assert not any(reads_var(x, "switched") or sets_var("switched")(x) for x in a), "$switched is still used"


def remove_dead_shell(a):
    for i in reversed(find(a, sets_var("shell"), count=3)):
        del a[i]


def name_loop_flags(a):
    # Settings menu loop.
    rename_var(a, "menu", "settingsMenuOpen")

    # The GIF quality menu loops while $loop is true; every other $loop waits for an a-Shell marker file.
    gif = find(a, lambda x: sets_var("loop")(x) and "WFInput" in params(x) and main_dict_key(params(x)["WFInput"]["Value"]) == "true", count=2)[0]
    assert ident(a[gif + 1]) == REPEAT_COUNT
    gif_end = block_end(a, gif + 1)
    rename_var(a, "loop", "gifMenuOpen", gif, gif_end + 1)
    rename_var(a, "loop", "handoffMarker")

    # Document the handoff once per polling site.
    sites = find(a, lambda x: sets_var("handoffMarker")(x) and "WFInput" not in params(x), count=4)
    for i in reversed(sites):
        a[i:i] = [comment(HANDOFF_DOC)]


def document_cross_run_state(a):
    # Lookup script (iOS) and its Node.js copy (Mac).
    lookup = find_one(a, matches(SCRIPTABLE, "TweetResultByRestId"))
    script = params(a[lookup])["script"]
    parts = parts_of(script["Value"])
    assert isinstance(parts[0], str) and parts[0].startswith("let id = '")
    script.update(token_string(JS_STATE_DOC + parts[0], *parts[1:]))

    mac = find_one(a, matches("is.workflow.actions.runshellscript", "TweetResultByRestId"))
    script = params(a[mac])["Script"]
    parts = parts_of(script["Value"])
    anchor = "(async () => {\nlet id = '"
    hits = [i for i, p in enumerate(parts) if isinstance(p, str) and anchor in p]
    assert len(hits) == 1
    parts[hits[0]] = parts[hits[0]].replace(anchor, "(async () => {\n" + JS_STATE_DOC + "let id = '")
    script.update(token_string(*parts))

    # The shortcut side of the login cooldown.
    wait = find_one(a, lambda x: ident(x) == CONDITIONAL and "'DictionaryKey': 'wait'" in repr(params(x)) and "tweetDict" in repr(params(x)))
    a[wait:wait] = [comment(COOLDOWN_DOC)]


def document_migrations(a):
    for version, doc in MIGRATIONS:
        i = find_one(a, lambda x: ident(x) == CONDITIONAL and "prefversion" in repr(params(x)) and params(x).get("WFNumberValue") == version)
        a[i:i] = [comment(doc)]


def transform(wf):
    a = wf["WFWorkflowActions"]
    explicit_dispatcher(a)
    explicit_foreground(a)
    remove_dead_shell(a)
    name_loop_flags(a)
    document_cross_run_state(a)
    document_migrations(a)
