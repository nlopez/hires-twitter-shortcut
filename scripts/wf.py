"""Helpers for reading and editing Shortcuts workflow plists."""

import copy
import itertools
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAC = ROOT / "mac"
OBJ = "￼"

ASHELL = "AsheKube.app.a-Shell-mini.ExecuteCommandIntent"
SCRIPTABLE = "dk.simonbs.Scriptable.RunScriptInlineIntent"
OPENAPP = "is.workflow.actions.openapp"
CONDITIONAL = "is.workflow.actions.conditional"
REPEAT_COUNT = "is.workflow.actions.repeat.count"

# Condition codes used by is.workflow.actions.conditional.
IS = 4
IS_NOT = 5
HAS_ANY_VALUE = 100
DOES_NOT_HAVE_ANY_VALUE = 101


# UUIDs come from a counter so that generating twice gives the same plist.
_UUID_NAMESPACE = uuid.UUID("6f1c2b7e-3a59-4d0e-9c41-000000000000")
_uuid_counter = itertools.count()


def new_uuid():
    return str(uuid.uuid5(_UUID_NAMESPACE, str(next(_uuid_counter)))).upper()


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


def attachment(value):
    return {"Value": value, "WFSerializationType": "WFTextTokenAttachment"}


def action(ident, **params):
    return {"WFWorkflowActionIdentifier": ident, "WFWorkflowActionParameters": params}


def ident(a):
    return a["WFWorkflowActionIdentifier"]


def params(a):
    return a["WFWorkflowActionParameters"]


def var(name, key=None, coerce=None):
    v = {"Type": "Variable", "VariableName": name}
    aggs = []
    if coerce:
        aggs.append({"Type": "WFCoercionVariableAggrandizement", "CoercionItemClass": coerce})
    if key:
        aggs.append({"Type": "WFDictionaryValueVariableAggrandizement", "DictionaryKey": key})
    if aggs:
        v["Aggrandizements"] = aggs
    return v


def output(a, name):
    """Reference to the output of action a."""
    return {"Type": "ActionOutput", "OutputUUID": params(a)["UUID"], "OutputName": name}


def comment(text):
    return action("is.workflow.actions.comment", WFCommentActionText=text)


def text(*parts):
    return action("is.workflow.actions.gettext", UUID=new_uuid(), WFTextActionText=token_string(*parts))


def set_var(name, value_ref):
    return action("is.workflow.actions.setvariable", WFVariableName=name, WFInput=attachment(value_ref))


def set_text_var(name, value):
    """Sets variable name to the literal text value."""
    t = text(value)
    return [t, set_var(name, output(t, "Text"))]


def condition_input(ref):
    return {"Type": "Variable", "Variable": attachment(ref)}


def if_start(group, ref, condition, string=None):
    p = {
        "GroupingIdentifier": group,
        "WFControlFlowMode": 0,
        "WFCondition": condition,
        "WFInput": condition_input(ref),
    }
    if string is not None:
        p["WFConditionalActionString"] = string
    return action(CONDITIONAL, **p)


def if_else(group):
    return action(CONDITIONAL, GroupingIdentifier=group, WFControlFlowMode=1)


def if_end(group, uuid_=None):
    return action(CONDITIONAL, GroupingIdentifier=group, WFControlFlowMode=2, UUID=uuid_ or new_uuid())


def if_block(ref, condition, string, then, otherwise=None):
    group = new_uuid()
    block = [if_start(group, ref, condition, string)] + then
    if otherwise is not None:
        block += [if_else(group)] + otherwise
    return block + [if_end(group)]


def walk(o, fn):
    """Calls fn on every dict inside o."""
    if isinstance(o, dict):
        fn(o)
        for v in o.values():
            walk(v, fn)
    elif isinstance(o, list):
        for v in o:
            walk(v, fn)


def block_end(actions, start):
    """Index of the action that closes the control-flow block opened at start."""
    group = params(actions[start])["GroupingIdentifier"]
    for i in range(start + 1, len(actions)):
        p = params(actions[i])
        if p.get("GroupingIdentifier") == group and p.get("WFControlFlowMode") == 2:
            return i
    raise AssertionError(f"block at {start} is not closed")


def find(actions, pred, count=1, start=0, end=None):
    """Indexes of actions matching pred in actions[start:end]; asserts how many match."""
    end = len(actions) if end is None else end
    hits = [i for i in range(start, end) if pred(actions[i])]
    assert len(hits) == count, f"expected {count} match(es), found {len(hits)}: {hits}"
    return hits


def find_one(actions, pred, start=0, end=None):
    return find(actions, pred, 1, start, end)[0]


def matches(ident_, *needles):
    """Predicate: action has identifier ident_ and its parameters contain every needle."""
    def pred(a):
        if ident(a) != ident_:
            return False
        r = repr(params(a))
        return all(n in r for n in needles)
    return pred


def sets_var(name):
    return lambda a: ident(a) == "is.workflow.actions.setvariable" and params(a).get("WFVariableName") == name


def reads_var(a, name):
    found = []
    walk(params(a), lambda d: found.append(d) if d.get("Type") == "Variable" and d.get("VariableName") == name else None)
    return bool(found)


def rename_var(actions, old, new, start=0, end=None):
    """Renames variable old to new in actions[start:end]."""
    end = len(actions) if end is None else end

    def fix(d):
        if d.get("Type") == "Variable" and d.get("VariableName") == old:
            d["VariableName"] = new

    for a in actions[start:end]:
        p = params(a)
        if ident(a) in ("is.workflow.actions.setvariable", "is.workflow.actions.appendvariable") and p.get("WFVariableName") == old:
            p["WFVariableName"] = new
        walk(p, fix)


def clone(a):
    c = copy.deepcopy(a)
    if "UUID" in params(c):
        params(c)["UUID"] = new_uuid()
    return c


def check(actions):
    """Asserts unique UUIDs, resolvable output references, and balanced control flow."""
    seen = {}
    for i, a in enumerate(actions):
        u = params(a).get("UUID")
        if u:
            assert u not in seen, f"duplicate UUID {u} at {seen[u]} and {i}"
            seen[u] = i
    dangling = []
    walk(actions, lambda d: dangling.append(d["OutputUUID"]) if d.get("Type") == "ActionOutput" and d.get("OutputUUID") not in seen else None)
    assert not dangling, f"references to missing actions: {sorted(set(dangling))}"
    stack = []
    for i, a in enumerate(actions):
        p = params(a)
        mode = p.get("WFControlFlowMode")
        if mode == 0:
            stack.append(p["GroupingIdentifier"])
        elif mode in (1, 2):
            assert stack and stack[-1] == p["GroupingIdentifier"], f"misnested control flow at {i}"
            if mode == 2:
                stack.pop()
    assert not stack, f"unclosed blocks: {stack}"
