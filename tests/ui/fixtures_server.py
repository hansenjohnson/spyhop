"""A static file server on 127.0.0.1:8799 for the walkthroughs that fetch from "the web" (tests/ui/fixtures)."""
import functools
import http.server
from pathlib import Path

root = Path(__file__).parent / "fixtures"
root.mkdir(exist_ok=True)
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
http.server.ThreadingHTTPServer(("127.0.0.1", 8799), handler).serve_forever()
