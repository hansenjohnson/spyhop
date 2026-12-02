"""0.74: Internet use (Settings → General): how much of the internet Spyhop may use on this computer.

full   everything (the default)
low    small text data only: trackers and the online overlays (refreshed at most hourly); no new map
       tiles, radar or online AIS; installs, downloads, updates and web templates after a yes
none   nothing: Spyhop makes no internet request

The setting is this computer's own (spyhop-local.json), and the devices sharing its survey follow it:
their map tiles already come through the laptop, and their browsers leave radar out. A blocked request
is refused where it would go out (TileService._download, the tracker poller, the updater, template and
speech-to-text downloads), so a control that was missed in the window still can't use data."""

from __future__ import annotations

import contextvars

MODES = ("full", "low", "none")
LABELS = {"full": "Full", "low": "Low data", "none": "No data"}

# what each kind of request is
KINDS = {
    "tiles": "new map tiles from the online map layers",
    "radar": "weather radar",
    "ais": "the online AIS map",
    "feeds": "online overlays (management areas and your own)",
    "trackers": "SPOT and inReach trackers",
    "area": "downloading a map area",
    "install": "installing the speech-to-text engine or downloading a model",
    "update": "checking for and installing updates",
    "template": "a template from a web address",
}

# True: allowed; "ask": allowed after a yes in the window (the server allows it); False: refused
POLICY = {
    "full": {k: True for k in KINDS},
    "low": {"tiles": False, "radar": False, "ais": False, "feeds": True, "trackers": True,
            "area": "ask", "install": "ask", "update": "ask", "template": "ask"},
    "none": {k: False for k in KINDS},
}

LOW_FEED_MIN = 60          # Low data: an online overlay is fetched at most hourly

# set around a request by its caller, read by TileService._download (which serves several kinds)
NET_KIND: contextvars.ContextVar[str] = contextvars.ContextVar("spyhop_net_kind", default="tiles")


def mode(settings: dict | None) -> str:
    m = str((settings or {}).get("internet_use") or "full")
    return m if m in MODES else "full"


def allows(settings: dict | None, kind: str) -> bool:
    """True if this kind of request may go out now ("ask" counts: the window asked)."""
    return bool(POLICY[mode(settings)].get(kind, False))


def message(settings: dict | None, kind: str) -> str:
    return (f"Not available in {LABELS[mode(settings)]} mode: {KINDS.get(kind, kind)} needs the internet. "
            "Change it in Settings → General → Internet use.")


def policy_public() -> dict:
    """For the window: what each mode allows."""
    return {"modes": list(MODES), "labels": LABELS, "kinds": KINDS, "policy": POLICY, "low_feed_min": LOW_FEED_MIN}


class Blocked(Exception):
    """A request the Internet use setting doesn't allow."""
