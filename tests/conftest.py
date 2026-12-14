"""Shared test set-up.

0.107: the laptop's app refuses changes without the X-Spyhop header (Spyhop's own pages send it), so the test clients
send it by default, as the pages do. A test of the refusal passes headers={} to TestClient."""
from aiohttp import test_utils

_init = test_utils.TestClient.__init__


def _with_header(self, *a, **kw):
    kw.setdefault("headers", {"X-Spyhop": "1"})
    _init(self, *a, **kw)


test_utils.TestClient.__init__ = _with_header
