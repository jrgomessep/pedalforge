"""TONE3000 (app/tone3000.py and the Firmware page's buttons) against a fake TONE3000 on 127.0.0.1: the PKCE
sign-in with the select_tone picker, the A2 Lite model of a NAM tone, IRs, credits, cancelling and a wrong
state. No network and no browser: the "browser" reads the authorize URL and calls the loopback back."""
import base64
import copy
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import device, firmware, settings, tone3000 as T  # noqa: E402,F401  (device: loader/ and g3/nam on sys.path)
import build_nam  # noqa: E402

USER = {"id": 7, "username": "riffer", "display_name": "Riff Lab", "url": "https://www.tone3000.com/riffer"}
TONES = {
    "11": {"id": 11, "title": "JCM800 Crunch", "format": "nam", "license": "cc-by", "user": USER,
           "url": "https://www.tone3000.com/tones/jcm800-crunch-11", "gear": "amp"},
    "12": {"id": 12, "title": "Big Rig", "format": "nam", "license": "t3k", "user": USER, "gear": "amp"},
    "21": {"id": 21, "title": "V30 4x12 Pack", "format": "ir", "license": "cc-by-nc", "user": USER, "gear": "cab"},
}
CAPTURE = Path("D:/Projetos/NAM/A2/Jcm800.nam")   # a real A2 file: a SlimmableContainer with the Lite inside
# As TONE3000 lists an A2 tone: one A2 file ("standard", the container) and older A1 sizes; the file decides.
MODELS = {
    "11": [{"id": 1, "name": "JCM800 A1 Lite", "size": "lite", "architecture_version": 1},
           {"id": 2, "name": "JCM800", "size": "standard", "architecture_version": "A2"},
           {"id": 3, "name": "JCM800 A1 Standard", "size": "standard", "architecture_version": 1}],
    "12": [{"id": 4, "name": "Big Standard", "size": "standard", "architecture_version": 1}],
    "21": [{"id": 5, "name": "V30 SM57", "size": "standard", "architecture_version": None},
           {"id": 6, "name": "V30 R121", "size": "standard", "architecture_version": None},
           {"id": 7, "name": "V30 Blend", "size": "standard", "architecture_version": None}],
}


class Fake(BaseHTTPRequestHandler):
    def _send(self, code, obj=None, raw=None):
        data = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth(self):
        return self.headers.get("Authorization") == "Bearer ACCESS"

    def do_POST(self):                                       # noqa: N802
        body = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        st = self.server.state
        ok = (body.get("grant_type") == "authorization_code" and body.get("code") == "CODE"
              and body.get("client_id") == T.CLIENT_ID and body.get("redirect_uri") == st.get("redirect")
              and base64.urlsafe_b64encode(hashlib.sha256(body.get("code_verifier", "").encode()).digest())
              .rstrip(b"=").decode() == st.get("challenge"))
        self._send(200, {"access_token": "ACCESS", "refresh_token": "R", "token_type": "bearer",
                         "expires_in": 3600}) if ok else self._send(400, {"error": "invalid_grant"})

    def do_GET(self):                                        # noqa: N802
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if not self._auth():
            return self._send(401, {"error": "unauthorized"})
        if u.path.startswith("/api/v1/tones/"):
            tid = u.path.rsplit("/", 1)[1]
            return self._send(200, TONES[tid]) if tid in TONES else self._send(404, {"error": "not found"})
        if u.path == "/api/v1/models":
            ms = copy.deepcopy(MODELS[q["tone_id"]])
            base = f"http://127.0.0.1:{self.server.server_address[1]}/files/"
            for m in ms:
                m["model_url"] = base + str(m["id"])
            return self._send(200, {"data": ms, "page": 1, "total_pages": 1})
        if u.path.startswith("/files/"):
            mid = u.path.rsplit("/", 1)[1]
            return self._send(200, raw=CAPTURE.read_bytes() if mid == "2" else f"model {mid}".encode())
        self._send(404, {})

    def log_message(self, *a):
        pass


@unittest.skipUnless(CAPTURE.exists(), "needs the A2 capture D:/Projetos/NAM/A2/Jcm800.nam")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        cls.srv.state = {}
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.saved = (T.API, T.SITE)
        T.API = f"http://127.0.0.1:{cls.srv.server_address[1]}/api/v1"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        T.API, T.SITE = cls.saved

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.urls, self.pages = [], []

    def browser(self, tone_id, state=None, canceled=False):
        """A browser that picks tone_id in TONE3000's page and goes back to the loopback."""
        def open_url(url):
            self.urls.append(url)
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
            self.srv.state.update(redirect=q["redirect_uri"], challenge=q["code_challenge"])
            back = {"canceled": "true"} if canceled else {"code": "CODE", "tone_id": tone_id}
            back["state"] = state or q["state"]
            go = q["redirect_uri"] + "?" + urllib.parse.urlencode(back)
            def back_to_app():
                time.sleep(0.1)
                self.pages.append(urllib.request.urlopen(go, timeout=5).read().decode("utf-8"))
            threading.Thread(target=back_to_app, daemon=True).start()
            return True
        return open_url


class ApiTest(Base):
    def test_nam_lite_download_and_credit(self):
        pick = T.fetch("nam", self.tmp.name, open_browser=self.browser("11"))
        self.assertEqual([m["id"] for m in T.nam_candidates(pick["models"])], [2])   # A1 is never a candidate
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.urls[0]).query))
        self.assertEqual((q["prompt"], q["format"], q["architecture"], q["code_challenge_method"]),
                         ("select_tone", "nam", "2", "S256"))
        self.assertTrue(q["redirect_uri"].startswith("http://127.0.0.1:"))
        path = T.get_nam(pick, build_nam.read_capture)
        self.assertEqual(path.read_bytes(), CAPTURE.read_bytes())      # the A2 file (Lite inside), not the A1 ones
        self.assertEqual(path.name, "JCM800.nam")
        self.assertEqual(path.suffix, ".nam")
        self.assertIn("Riff Lab - JCM800 Crunch (11)", str(path.parent))
        info = T.credit(path)
        self.assertEqual((info["creator"], info["license"], info["title"]), ("Riff Lab", "cc-by", "JCM800 Crunch"))
        self.assertIn("CC BY", T.credit_text(info, html=False))
        self.assertIn("jcm800-crunch-11", T.credit_text(info))
        self.assertIsNone(T.credit(Path(self.tmp.name) / "other.nam"))
        self.assertIn("ok\">✓", self.pages[0])                        # the browser's page says it worked
        self.assertIn("TONE3000", self.pages[0])

    def test_no_lite(self):
        pick = T.fetch("nam", self.tmp.name, open_browser=self.browser("12"))
        self.assertEqual(T.sizes(pick["models"]), ["A1 standard"])
        with self.assertRaises(T.T3kError) as e:
            T.get_nam(pick, build_nam.read_capture)
        self.assertEqual(str(e.exception), "no-lite")

    def test_a_wrong_file_is_deleted(self):
        """A candidate whose file is not an A2 Lite is tried, deleted, and the next one taken."""
        ms = [{"id": 9, "name": "Bad", "size": "lite", "architecture_version": 2},
              {"id": 2, "name": "Good", "size": "standard", "architecture_version": 2}]
        base = f"http://127.0.0.1:{self.srv.server_address[1]}/files/"
        for m in ms:
            m["model_url"] = base + str(m["id"])
        self.srv.state.clear()
        pick = {"token": "ACCESS", "tone": TONES["11"], "models": ms, "folder": Path(self.tmp.name) / "t"}
        path = T.get_nam(pick, build_nam.read_capture)
        self.assertEqual(path.name, "Good.nam")
        self.assertFalse((Path(self.tmp.name) / "t" / "Bad.nam").exists())

    def test_irs(self):
        pick = T.fetch("ir", self.tmp.name, open_browser=self.browser("21"))
        self.assertNotIn("architecture", self.urls[0])
        paths = T.get_irs(pick, pick["models"][:2])
        self.assertEqual([p.name for p in paths], ["V30 SM57.wav", "V30 R121.wav"])
        self.assertEqual(T.credit(paths[1])["license"], "cc-by-nc")

    def test_cancel_and_wrong_state(self):
        with self.assertRaises(T.Cancelled):
            T.fetch("nam", self.tmp.name, open_browser=self.browser("11", canceled=True))
        end = time.time() + 5                    # the browser's thread reads the page after the app has answered
        while not self.pages and time.time() < end:
            time.sleep(0.02)
        self.assertIn("no\">–", self.pages[-1])
        with self.assertRaises(T.T3kError) as e:
            T.fetch("nam", self.tmp.name, open_browser=self.browser("11", state="forged"))
        self.assertNotIsInstance(e.exception, T.Cancelled)
        with self.assertRaises(T.Cancelled):                            # cancelled in the app while waiting
            T.select_tone("nam", cancelled=lambda: True, open_browser=lambda url: True)


class PageTest(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def page(self):
        saved = settings.save
        settings.save = lambda cfg: None
        self.addCleanup(lambda: setattr(settings, "save", saved))
        cfg = {**copy.deepcopy(settings.DEFAULTS), "pedal": "g3"}
        pg = firmware.FirmwarePage(NS(cfg=cfg, settings_page=NS(refresh=lambda: None), set_busy=lambda b: None))
        pg.t3k_root = lambda: Path(self.tmp.name)
        pg.t3k_show = lambda box: None
        self.errors = []
        pg.t3k_error = self.errors.append
        return pg

    def wait(self, cond, secs=10):
        end = time.monotonic() + secs
        while not cond() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertTrue(cond())

    def test_nam_button(self):
        pg = self.page()
        pg.t3k_open = self.browser("11")
        pg.t3k_nam()
        self.wait(lambda: pg.nam.capture)
        self.assertTrue(pg.nam.capture.endswith("JCM800.nam"))
        self.wait(lambda: "A2 Lite" in pg.nam_gear.text())
        self.assertIn("Riff Lab", pg.nam_credit.text())
        self.assertFalse(pg.t3k_busy)

    def test_remove_capture(self):
        from PySide6.QtWidgets import QMessageBox
        pg = self.page()
        pg.t3k_open = self.browser("11")
        pg.t3k_nam()
        self.wait(lambda: pg.nam.capture)
        path = Path(pg.nam.capture)
        self.assertTrue(pg.btn_nam_clear.isVisibleTo(pg))
        pg.ask_box = lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.RejectRole)
        pg._nam_clear()                                                  # cancelled: nothing changes
        self.assertEqual(pg.nam.capture, str(path))
        pg.ask_box = lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole)
        pg._nam_clear()                                                  # taken out and the download deleted
        self.assertEqual(pg.nam.capture, "")
        self.assertFalse(path.exists())
        self.assertFalse(path.parent.exists())
        self.assertFalse(pg.btn_nam_clear.isVisibleTo(pg))
        mine = Path(self.tmp.name) / "mine.nam"                          # not from TONE3000: never deleted
        mine.write_bytes(CAPTURE.read_bytes())
        pg.nam.capture = str(mine)
        pg._nam_clear()
        self.assertEqual((pg.nam.capture, mine.exists()), ("", True))

    def test_library(self):
        """Baixados: what was downloaded comes back with no network; Usar, in use, Apagar."""
        from PySide6.QtWidgets import QMessageBox
        from app.t3k_library import Library
        pg = self.page()
        pg.t3k_open = self.browser("11")
        pg.t3k_nam()
        self.wait(lambda: pg.nam.capture)
        cap = Path(pg.nam.capture)
        pg.t3k_open = self.browser("21")
        pg.t3k_choose = lambda tone, ms, room: ms
        pg._t3k_irs("nam")
        self.wait(lambda: len(pg.nam.irs) == 3)
        irs = [Path(x) for x in pg.nam.irs]
        found = T.downloads(self.tmp.name)
        self.assertEqual(sorted(d["info"]["title"] for d in found), ["JCM800 Crunch", "V30 4x12 Pack"])
        d = Library(pg, self.tmp.name, (".wav",), pg.t3k_in_use())          # CabIR: only the IRs
        self.assertEqual(sorted(f.name for f in d.files(checked=False)), sorted(f.name for f in irs))
        d.search.setText("jcm")
        self.assertTrue(all(d.tree.topLevelItem(k).isHidden() for k in range(d.tree.topLevelItemCount())))
        pg._nam_remove(2)                                                   # V30 Blend no longer in use
        shown = []
        def use_two(dlg):
            shown.append(dlg)
            dlg.check(irs[2])
            dlg.check(irs[0])                                               # in use: not deleted
            dlg.tell = lambda text: shown.append(text)
            dlg.ask = lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole)
            dlg._delete()
            self.assertFalse(irs[2].exists())
            self.assertTrue(irs[0].exists())
            self.assertIn(irs[0].name, shown[-1])
            dlg.check(cap)
            dlg._use()
            return True
        pg.run_library = use_two
        pg.nam.capture = ""
        pg.t3k_library("nam")
        self.assertEqual(Path(pg.nam.capture), cap)                         # used again, no download

    def test_nam_without_lite_says_so(self):
        pg = self.page()
        pg.t3k_open = self.browser("12")
        pg.t3k_nam()
        self.wait(lambda: self.errors)
        self.assertIn("A2 Lite", self.errors[0])
        self.assertEqual(pg.nam.capture, "")

    def test_cabir_irs(self):
        pg = self.page()
        pg.t3k_open = self.browser("21")
        pg.t3k_choose = lambda tone, ms, room: ms[1:]
        pg._t3k_irs("cabir")
        self.wait(lambda: pg.project.irs)
        self.assertEqual([i.file_name() for i in pg.project.irs], ["V30 R121.wav", "V30 Blend.wav"])
        self.assertIn("CC BY-NC", pg.cards[0].credit.text())


if __name__ == "__main__":
    unittest.main()
