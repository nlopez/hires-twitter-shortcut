"""Points the shortcut's update check and download at this repository.

Upstream checks gluebyte's update server and downloads from RoutineHub. That
build is iOS-only, so installing it would replace this version everywhere it
syncs. This checks VERSION in this repository instead and downloads the latest
GitHub release.
"""

from wf import ROOT, SCRIPTABLE, comment, find_one, ident, matches, params, parts_of, token_string

REPO = "https://github.com/nlopez/hires-twitter-shortcut"
VERSION_URL = "https://raw.githubusercontent.com/nlopez/hires-twitter-shortcut/main/VERSION"
DOWNLOAD_URL = REPO + "/releases/latest/download/HiRes.Twitter.shortcut"
UPSTREAM_PAGE = "https://routinehub.co/shortcut/7912/"
UPSTREAM_CHECK = "'https://update.gluebyte.workers.dev/?id=' + shortcut"


def version():
    """First line of VERSION, which the update check compares against."""
    return (ROOT / "VERSION").read_text().splitlines()[0].strip()


def text_value(s):
    return {"Value": {"string": s}, "WFSerializationType": "WFTextTokenString"}


def main_dict_items(a):
    i = find_one(a, lambda x: ident(x) == "is.workflow.actions.list" and "shortcutpage" in repr(params(x)))
    return params(a[i])["WFItems"][0]["WFValue"]["Value"]["Value"]["WFDictionaryFieldValueItems"]


def set_item(items, key, value):
    for it in items:
        if it["WFKey"]["Value"]["string"] == key:
            it["WFValue"] = text_value(value)
            return
    items.append({"WFItemType": 0, "WFKey": text_value(key), "WFValue": text_value(value)})


def transform(wf):
    a = wf["WFWorkflowActions"]

    items = main_dict_items(a)
    set_item(items, "version", version())
    set_item(items, "shortcutpage", REPO)
    set_item(items, "gotoweb", "🌏  Go to GitHub")
    set_item(items, "upstreampage", UPSTREAM_PAGE)

    header = params(a[0])
    assert "routinehub.co/user/gluebyte" in header["WFCommentActionText"]
    header["WFCommentActionText"] += f"\n\nmacOS version and updates: {REPO}"

    # "Contact gluebyte on RoutineHub" opened shortcutpage, which now points here.
    contact = find_one(a, lambda x: ident(x) == "is.workflow.actions.comment" and "CONTACT" in params(x)["WFCommentActionText"])
    assert ident(a[contact + 1]) == "is.workflow.actions.openurl"
    params(a[contact + 1])["WFInput"]["Value"]["Aggrandizements"][0]["DictionaryKey"] = "upstreampage"

    # The tweet lookup script also runs the once-a-day update check.
    lookup = find_one(a, matches(SCRIPTABLE, "TweetResultByRestId"))
    script = params(a[lookup])["script"]
    parts = parts_of(script["Value"])
    hits = [i for i, p in enumerate(parts) if isinstance(p, str) and UPSTREAM_CHECK in p]
    assert len(hits) == 1, "update check URL not found in the lookup script"
    parts[hits[0]] = parts[hits[0]].replace(UPSTREAM_CHECK, repr(VERSION_URL))
    # An error page such as GitHub's "404: Not Found" would read as a new version.
    read = "output.version = await r.loadString()"
    hits = [i for i, p in enumerate(parts) if isinstance(p, str) and read in p]
    assert len(hits) == 1, "update check response handling not found"
    parts[hits[0]] = parts[hits[0]].replace(read, "let body = await r.loadString()\n\t\t\tif (r.response.statusCode === 200) output.version = body")
    script.update(token_string(*parts))

    # "Download Update" built a RoutineHub link from the id: line of the update text.
    match = find_one(a, matches("is.workflow.actions.text.match", "(?<=\\\\nid:).+"))
    expand = match + 1
    assert ident(a[expand]) == "is.workflow.actions.url.expand"
    a[match] = comment("Downloads the latest release from GitHub.")
    params(a[expand])["URL"] = text_value(DOWNLOAD_URL)
