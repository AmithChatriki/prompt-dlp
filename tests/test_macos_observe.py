"""The accessibility tree walk, run against a fake tree: PyObjC is not needed."""

from prompt_dlp.platform.macos.observe import find_web_area

# element -> (role, children)
TREE = {
    "window": ("AXWindow", ["toolbar", "split"]),
    "toolbar": ("AXToolbar", ["back", "address"]),
    "back": ("AXButton", []),
    "address": ("AXTextField", []),
    "split": ("AXSplitGroup", ["sidebar", "page"]),
    "sidebar": ("AXGroup", []),
    "page": ("AXGroup", ["area"]),
    "area": ("AXWebArea", ["frame"]),
    "frame": ("AXGroup", ["inner"]),
    "inner": ("AXWebArea", []),  # an iframe; the outer page comes first
}


def role(e):
    return TREE[e][0]


def children(e):
    return TREE[e][1]


def test_finds_the_page_web_area_not_an_iframe():
    assert find_web_area("window", role, children) == "area"


def test_returns_none_when_there_is_no_web_area():
    assert find_web_area("toolbar", role, children) is None


def test_stops_after_the_limit():
    endless = lambda e: [e + 1]  # noqa: E731  (a tree with no end)
    assert find_web_area(0, lambda e: "AXGroup", endless, limit=50) is None
