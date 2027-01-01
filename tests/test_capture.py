"""capture.mjs in a real browser, against two local servers. Skipped where there is no Chrome or Node 22."""
import http.server
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins/design-directions/scripts"
sys.path.insert(0, str(SCRIPTS))
import studio  # noqa: E402

try:
    CHROME = studio.find_chrome()
except SystemExit:
    CHROME = None
NODE = shutil.which("node")
NODE_OK = NODE and int(subprocess.run([NODE, "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True).stdout or 0) >= 22

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><rect width="20" height="20" fill="red"/></svg>'
SPRITE = '<svg xmlns="http://www.w3.org/2000/svg"><symbol id="x" viewBox="0 0 9 9"><path d="M1 2h3"/></symbol></svg>'
PAGE = """<!doctype html><html><head><title>T</title><link rel="stylesheet" href="/main.css"></head><body>
<nav>Menu</nav><button>Go</button><div class="f"><input placeholder="p"><input type="hidden" value="secret-token"></div>
<img src="http://127.0.0.1:%(cdn)d/cdn"><img src="/logo"><img src="/gone.png"><svg><use href="/icons.svg#x"></use></svg>
<video poster="/logo"></video><x-card></x-card><div style="height:10000px"></div><p>End</p>
<script>const r = document.querySelector("x-card").attachShadow({mode: "open"});
r.innerHTML = "<style>p{color:teal}</style><p>In the shadow</p>"</script></body></html>"""
CSS = """@import url("print.css") print; @import url("http://127.0.0.1:%(cdn)d/fonts.css");
button:focus-visible{outline:3px solid red} .f:focus-within{color:blue} input:placeholder-shown{color:green}
.unused{color:pink} @media (prefers-color-scheme:dark){body{background:#010203}}"""


class Server:
    def __init__(self, pages):
        self.pages, self.cookies, self.visits = pages, [], 0
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = outer.pages.get(self.path)
                self.send_response(200 if body else 404)
                if body:
                    self.send_header("Content-Type", body[0])
                if self.path == "/":
                    outer.visits += 1
                    outer.cookies.append(self.headers.get("Cookie"))
                    self.send_header("Set-Cookie", "turn=%d; Path=/" % outer.visits)
                self.end_headers()
                self.wfile.write(body[1].encode() if body else b"")

            def log_message(self, *_):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@unittest.skipUnless(CHROME and NODE_OK, "needs Chrome and Node 22")
class Capture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, CHROME_PATH=CHROME, XDG_DATA_HOME=str(self.tmp / "data"))
        cdn = Server({"/cdn": ("image/svg+xml", SVG), "/fonts.css": ("text/css", "p{margin:1px}")})
        names = {"cdn": cdn.port}
        self.site = Server({"/": ("text/html", PAGE % names), "/main.css": ("text/css", CSS % names),
                            "/print.css": ("text/css", "nav{display:none}"), "/logo": ("image/svg+xml", SVG),
                            "/icons.svg": ("image/svg+xml", SPRITE)})
        self.cdn = cdn
        for s in (cdn, self.site):
            self.addCleanup(s.http.server_close)
            self.addCleanup(s.http.shutdown)

    def capture(self, *args):
        r = subprocess.run([NODE, str(SCRIPTS / "capture.mjs"), "http://127.0.0.1:%d/" % self.site.port, str(self.tmp / "out"),
                            "--wait", "100", *args], env=self.env, capture_output=True, text=True, timeout=90)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout, (self.tmp / "out/ui.html").read_text()

    def test_the_copy_is_complete(self):
        out, page = self.capture("--viewport", "390x844")
        for kept in ("button:focus-visible", ".f:focus-within", "placeholder-shown", 'shadowrootmode="open"', "In the shadow",
                     "teal", 'd="M1 2h3"', "@media print"):
            self.assertIn(kept, page)
        for dropped in (".unused", "secret-token", "<script", "@import", "@@file"):
            self.assertNotIn(dropped, page)
        self.assertRegex(page, r'href="http://127.0.0.1:%d/fonts.css"' % self.cdn.port)
        images = re.findall(r'(?:src|poster)="([^"]+)"', page)
        self.assertEqual([x.rsplit("/", 1)[-1] for x in images], ["1.svg", "2.svg", "gone.png", "2.svg"])
        self.assertEqual((self.tmp / "out" / images[0]).read_text(), SVG)
        self.assertEqual(re.findall("missing: (.*)", out), ["http://127.0.0.1:%d/gone.png" % self.site.port])
        # Two real pixels per CSS pixel on a phone, and no more than Chrome can draw.
        size = struct.unpack(">II", (self.tmp / "out/full.png").read_bytes()[16:24])
        self.assertEqual(size, (780, 16384))

    def test_pictures_use_the_chosen_theme(self):
        page = self.tmp / "p.html"
        page.write_text("<style>@media (prefers-color-scheme:dark){body{background:#000}}</style>")
        shots = []
        for name, dark in (("light", False), ("dark", True)):
            shots.append(self.tmp / (name + ".png"))
            self.assertTrue(studio.screenshot(CHROME, page, shots[-1], 900, 300, dark))
        self.assertNotEqual(shots[0].read_bytes(), shots[1].read_bytes())

    def test_a_sign_in_lasts_over_several_captures(self):
        (self.tmp / "data/oligarchy/design-directions/browser-profile").mkdir(parents=True)
        for _ in range(3):
            self.capture("--viewport", "1440x900")
        self.assertEqual(self.site.cookies, [None, "turn=1", "turn=2"])


if __name__ == "__main__":
    unittest.main()
