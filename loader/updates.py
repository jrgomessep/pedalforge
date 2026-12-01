"""updates.py - is there a newer PedalForge release on GitHub?

Asks GitHub's public API for the latest published release of REPO (no login, no data
about the user; drafts and pre-releases are not "latest"). Never raises: without
internet, with no release yet or with an unexpected answer, newer() returns None.
Version 1.0 only tells the user; the download is done by hand from the release page.
"""
import json
import re
import sys
import urllib.request

from version import REPO, VERSION

API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"


def parse(v):
    """'v1.2.3' / '1.2.3' -> (1, 2, 3); None if it is not a version."""
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)$", (v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def latest(timeout=5):
    req = urllib.request.Request(API, headers={"User-Agent": "PedalForge-Loader",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return dict(version=d["tag_name"].lstrip("v"), url=d.get("html_url") or PAGE, notes=d.get("body") or "")


def newer(current=VERSION, timeout=5):
    """The latest release if it is newer than `current`, else None."""
    try:
        info = latest(timeout)
    except Exception:                                            # noqa: BLE001
        return None
    a, b = parse(info["version"]), parse(current)
    return info if a and b and a > b else None


def packaged():
    """True when running from the release .exe (PyInstaller), False from the source code."""
    return bool(getattr(sys, "frozen", False))


if __name__ == "__main__":
    print("this version:", VERSION)
    print("newer release:", newer() or "none")
