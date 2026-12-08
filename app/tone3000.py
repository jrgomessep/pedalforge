"""TONE3000 (https://www.tone3000.com): NAM captures and cabinet IRs picked in TONE3000's own browser
page and downloaded for the player (no Qt here).

The independent tier of the TONE3000 API (free for an open-source app, with "Powered by TONE3000" and a
link): OAuth 2.0 with PKCE and the select_tone prompt. The system browser opens TONE3000's tone picker;
the player signs in with their own account and picks a tone; TONE3000 sends the browser back to a
loopback address (http://127.0.0.1:<port>/callback, accepted without registering) with a code and the
tone's id; the code becomes an access token, used once to read the tone and download the files the player
asked for. No secret is in the app (only the publishable key) and no token is kept.

Each tone keeps its creator and license in tone3000.json next to its files (credit()), as the API terms
ask: creator names and licenses are shown, never removed. Only what the player picks is downloaded."""
import base64
import hashlib
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .i18n import t

CLIENT_ID = "t3k_pub_x0uP3_-UDo2eLSJPTYDI0Bxu4RvI81gM"    # PedalForge's publishable key (safe in client code)
SITE = "https://www.tone3000.com"
API = SITE + "/api/v1"
SIDECAR = "tone3000.json"
LICENSES = {"t3k": "T3K", "cc-by": "CC BY", "cc-by-sa": "CC BY-SA", "cc-by-nc": "CC BY-NC",
            "cc-by-nc-sa": "CC BY-NC-SA", "cc-by-nd": "CC BY-ND", "cc-by-nc-nd": "CC BY-NC-ND", "cco": "CC0"}
TIMEOUT = 600                                               # seconds to pick a tone in the browser


class T3kError(Exception):
    pass


class Cancelled(T3kError):
    pass


# ---------------------------------------------------------------- OAuth (PKCE, loopback)
def pkce():
    """(verifier, S256 challenge)."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


PAGE = """<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>PedalForge</title>
<style>
body {{ margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
  background: #0f1014; color: #e8e8ea; font: 15px/1.5 "Segoe UI", Inter, system-ui, sans-serif; }}
.card {{ background: #17181c; border: 1px solid #2c2e35; border-radius: 16px; padding: 36px 44px;
  max-width: 460px; text-align: center; box-shadow: 0 12px 40px rgba(0,0,0,.45); }}
.brand {{ font-weight: 700; letter-spacing: .5px; color: #f2b24c; font-size: 13px; text-transform: uppercase; }}
.mark {{ width: 56px; height: 56px; border-radius: 28px; margin: 18px auto 14px; display: flex;
  align-items: center; justify-content: center; font-size: 28px; font-weight: 700; }}
.ok {{ background: #183825; color: #7fe0a3; }} .no {{ background: #2a2c33; color: #8d909a; }}
h1 {{ font-size: 21px; margin: 0 0 8px; }} p {{ color: #a9acb5; margin: 0; }}
.foot {{ margin-top: 22px; font-size: 12px; color: #6b6f79; }} .foot a {{ color: #8d909a; }}
</style></head><body><div class="card">
<div class="brand">PedalForge</div><div class="mark {cls}">{mark}</div>
<h1>{title}</h1><p>{text}</p>
<div class="foot">Powered by <a href="https://www.tone3000.com">TONE3000</a></div>
</div></body></html>"""


def callback_page(ok):
    """The page the browser shows when TONE3000 sends it back to PedalForge."""
    from .i18n import lang
    if ok:
        title, text = t("Pronto!", "Done!"), t("O PedalForge já está baixando o que você escolheu e voltou para a "
                                              "frente da tela. Pode fechar esta aba.", "PedalForge is downloading what "
                                              "you picked and is back in front. You can close this tab.")
    else:
        title, text = t("Nada foi escolhido", "Nothing was picked"), t("Pode fechar esta aba e voltar ao PedalForge.",
                                                                      "You can close this tab and go back to PedalForge.")
    return PAGE.format(lang="pt-BR" if lang() == "pt" else "en", cls="ok" if ok else "no", mark="✓" if ok else "–",
                       title=title, text=text)


class _Callback(BaseHTTPRequestHandler):
    def do_GET(self):                                       # noqa: N802 (http.server's name)
        url = urllib.parse.urlparse(self.path)
        if url.path != "/callback":
            self.send_error(404)
            return
        q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        self.server.result = q
        ok = bool(q.get("tone_id") and q.get("code") and not q.get("canceled") and not q.get("error"))
        data = callback_page(ok).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):                              # quiet
        pass


def authorize_url(redirect, challenge, state, fmt, gears=None):
    q = {"client_id": CLIENT_ID, "redirect_uri": redirect, "response_type": "code", "code_challenge": challenge,
         "code_challenge_method": "S256", "state": state, "prompt": "select_tone", "format": fmt}
    if fmt == "nam":
        q["architecture"] = "2"                             # A2: the only NAM the pedal runs (as Lite)
    if gears:
        q["gears"] = gears
    return f"{API}/oauth/authorize?" + urllib.parse.urlencode(q)


def _post_form(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded",
                                          "Accept": "application/json", "User-Agent": "PedalForge"})
    return _json(req)


def _json(req):
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8"))
            detail = detail.get("error_description") or detail.get("error") or detail.get("message") or detail
        except (ValueError, AttributeError):
            detail = e.reason
        raise T3kError(f"TONE3000: HTTP {e.code} ({detail})") from None
    except urllib.error.URLError as e:
        raise T3kError("TONE3000: " + t(f"sem conexão ({e.reason})", f"no connection ({e.reason})")) from None
    except ValueError:
        raise T3kError("TONE3000: " + t("resposta inválida", "invalid answer")) from None


def select_tone(fmt, gears=None, cancelled=lambda: False, open_browser=webbrowser.open, timeout=TIMEOUT):
    """Opens TONE3000's tone picker in the browser and waits for the player's choice.
    Returns (access token, tone id). Raises Cancelled when the player gives up (or cancelled() turns true)."""
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(24)
    server = HTTPServer(("127.0.0.1", 0), _Callback)
    server.result = None
    server.timeout = 0.25
    redirect = f"http://127.0.0.1:{server.server_address[1]}/callback"
    try:
        if not open_browser(authorize_url(redirect, challenge, state, fmt, gears)):
            raise T3kError(t("não consegui abrir o navegador", "could not open the browser"))
        end = time.monotonic() + timeout
        while server.result is None:
            if cancelled() or time.monotonic() > end:
                raise Cancelled("cancelled")
            server.handle_request()
        q = server.result
    finally:
        server.server_close()
    if q.get("state") != state:
        raise T3kError("TONE3000: " + t("resposta de outra sessão (state)", "answer from another session (state)"))
    if q.get("error"):
        raise T3kError(f"TONE3000: {q.get('error_description') or q['error']}")
    if q.get("canceled") or not q.get("tone_id") or not q.get("code"):
        raise Cancelled("nothing picked")
    tok = _post_form(f"{API}/oauth/token", {"grant_type": "authorization_code", "code": q["code"],
                                            "code_verifier": verifier, "redirect_uri": redirect,
                                            "client_id": CLIENT_ID})
    if not isinstance(tok, dict) or not tok.get("access_token"):
        raise T3kError("TONE3000: " + t("sem token de acesso", "no access token"))
    return tok["access_token"], q["tone_id"]


# ---------------------------------------------------------------- tone, models, download
def _get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                                               "User-Agent": "PedalForge"})
    return _json(req)


def tone(token, tone_id):
    return _get(f"{API}/tones/{urllib.parse.quote(str(tone_id))}", token)


def models(token, tone_id):
    """All the tone's models (the list may come in pages)."""
    out, page = [], 1
    while True:
        r = _get(f"{API}/models?" + urllib.parse.urlencode({"tone_id": tone_id, "page": page, "page_size": 100}),
                 token)
        items = r if isinstance(r, list) else (r or {}).get("data") or []
        out += [m for m in items if isinstance(m, dict)]
        total = (r or {}).get("total_pages") if isinstance(r, dict) else None
        if not items or not total or page >= int(total):
            return out
        page += 1


def _arch(m):
    """ "2" for an A2 model, whatever way the API writes it (2, "2", "A2", "a2", "2.0")."""
    return str(m.get("architecture_version") or "").strip().lower().lstrip("a")


def is_lite_a2(m):
    return str(m.get("size") or "").strip().lower() == "lite" and _arch(m).startswith("2")


def nam_model(ms):
    """The A2 Lite model of a NAM tone as the API labels it, or None."""
    return next((m for m in ms if is_lite_a2(m)), None)


def nam_candidates(ms, most=4):
    """The models that may hold an A2 Lite, the likeliest first: labelled Lite, then any A2 (an A2 file can be
    a "SlimmableContainer" with the Lite inside it), then the rest. The file decides (get_nam's check)."""
    ms = [m for m in ms if m.get("model_url") and not _arch(m).startswith("1")]     # an A1 is never an A2 Lite
    lite = [m for m in ms if str(m.get("size") or "").strip().lower() == "lite"]
    lite.sort(key=lambda m: not _arch(m).startswith("2"))
    a2 = [m for m in ms if m not in lite and _arch(m).startswith("2")]
    rest = [m for m in ms if m not in lite and m not in a2]
    return (lite + a2 + rest)[:most]


def sizes(ms):
    return sorted({f"A{_arch(m) or '?'} {m.get('size')}" for m in ms if m.get("size")})


def creator(tn):
    u = tn.get("user") or {}
    return u.get("display_name") or u.get("username") or ""


def license_name(tn):
    lic = str(tn.get("license") or "")
    return LICENSES.get(lic, lic.upper())


def _safe(name, limit=60):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return (name or "tone")[:limit].rstrip(" .")


def folder(root, tn):
    """<root>/<creator> - <title> (id) for a tone."""
    return Path(root) / _safe(f"{creator(tn) or 'TONE3000'} - {tn.get('title') or 'tone'} ({tn.get('id')})", 90)


def download(token, m, dest, ext):
    """Downloads one model into dest (a file named after the model). Returns the path."""
    url = m.get("model_url")
    if not url:
        raise T3kError("TONE3000: " + t("arquivo sem endereço de download", "file with no download address"))
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    stem = _safe(m.get("name") or f"model {m.get('id')}")
    path = dest / (stem if stem.lower().endswith(ext) else stem + ext)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "PedalForge"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        raise T3kError("TONE3000: " + t(f"HTTP {e.code} ao baixar", f"HTTP {e.code} while downloading")) from None
    except urllib.error.URLError as e:
        raise T3kError("TONE3000: " + t(f"sem conexão ({e.reason})", f"no connection ({e.reason})")) from None
    if not data:
        raise T3kError("TONE3000: " + t("arquivo vazio", "empty file"))
    path.write_bytes(data)
    return path


def write_sidecar(dest, tn, files):
    """tone3000.json: the tone's title, creator, license and page, kept with its files."""
    u = tn.get("user") or {}
    info = {"id": tn.get("id"), "title": tn.get("title") or "", "creator": creator(tn),
            "creator_url": u.get("url") or "", "license": tn.get("license") or "",
            "url": tn.get("url") or f"{SITE}/tones/{tn.get('id')}", "format": tn.get("format") or "",
            "gear": tn.get("gear") or "", "files": sorted({Path(f).name for f in files})}
    p = Path(dest) / SIDECAR
    old = {}
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    info["files"] = sorted(set(info["files"]) | set(old.get("files") or []))
    p.write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    return info


def credit(path):
    """The TONE3000 credit of a downloaded file ({title, creator, license, url} from its folder's
    tone3000.json), or None for files that did not come from TONE3000."""
    if not path:
        return None
    p = Path(path)
    try:
        info = json.loads((p.parent / SIDECAR).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if p.name not in (info.get("files") or []):
        return None
    return info


def delete_download(path):
    """Deletes a file downloaded from TONE3000 and takes it out of its tone3000.json; the tone's folder goes too
    when nothing else of it is left. Files that did not come from TONE3000 are not touched."""
    p = Path(path)
    if credit(p) is None:
        return False
    p.unlink(missing_ok=True)
    side = p.parent / SIDECAR
    try:
        info = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    info["files"] = [f for f in info.get("files") or [] if f != p.name]
    if info["files"]:
        side.write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        side.unlink(missing_ok=True)
        try:
            p.parent.rmdir()                                # only when empty
        except OSError:
            pass
    return True


def downloads(root):
    """What was downloaded from TONE3000 into root, from the tone3000.json files: [{"folder", "info",
    "files": [paths that still exist], "date": the newest file's time}], newest first. No network."""
    out = []
    for side in Path(root).glob(f"*/{SIDECAR}"):
        try:
            info = json.loads(side.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        files = [side.parent / f for f in info.get("files") or [] if (side.parent / f).is_file()]
        if not files:
            continue
        out.append({"folder": side.parent, "info": info, "files": sorted(files, key=lambda f: f.name.lower()),
                    "date": max(f.stat().st_mtime for f in files)})
    return sorted(out, key=lambda d: -d["date"])


def credit_text(info, html=True):
    """ "TONE3000 · <title> · by <creator> · <license>" (with links when html)."""
    lic = LICENSES.get(info.get("license") or "", str(info.get("license") or "").upper())
    title, who = info.get("title") or "", info.get("creator") or ""
    if not html:
        return " · ".join(x for x in ("TONE3000", title, t(f"por {who}", f"by {who}") if who else "", lic) if x)
    link = "color:#f2b24c; text-decoration:none"
    parts = [f"<a href='{SITE}' style='{link}'>TONE3000</a>",
             f"<a href='{info.get('url')}' style='{link}'>{_esc(title)}</a>" if info.get("url") else _esc(title)]
    if who:
        name = f"<a href='{info['creator_url']}' style='{link}'>{_esc(who)}</a>" if info.get("creator_url") else _esc(who)
        parts.append(t("por ", "by ") + name)
    if lic:
        parts.append(_esc(lic))
    return " · ".join(p for p in parts if p)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- the whole pick
def fetch(fmt, root, gears=None, cancelled=lambda: False, open_browser=webbrowser.open, log=lambda s: None):
    """The player picks a tone in TONE3000's page; returns {"token", "tone", "models", "folder"} for the
    caller to download from (pick_irs / get_nam). fmt: "nam" or "ir"."""
    log("browser")
    token, tone_id = select_tone(fmt, gears, cancelled, open_browser)
    log("reading")
    tn = tone(token, tone_id)
    if not isinstance(tn, dict):
        raise T3kError("TONE3000: " + t("tom não encontrado", "tone not found"))
    ms = models(token, tone_id)
    return {"token": token, "tone": tn, "models": ms, "folder": folder(root, tn)}


def get_nam(pick, check=None, log=lambda s: None):
    """Downloads the A2 Lite of a picked NAM tone. check(path) raises ValueError when a file is not an A2 Lite
    the pedal runs (build_nam.read_capture): the candidates are tried in turn and the ones that fail are
    deleted. Returns the .nam path; T3kError("no-lite") when none is."""
    for m in nam_candidates(pick["models"]):
        log(f"TONE3000 model: {json.dumps({k: m.get(k) for k in ('id', 'name', 'size', 'architecture_version')})}")
        path = download(pick["token"], m, pick["folder"], ".nam")
        if check is not None:
            try:
                check(path)
            except ValueError as e:
                log(f"  -> {e}")
                path.unlink(missing_ok=True)
                continue
        write_sidecar(pick["folder"], pick["tone"], [path])
        return path
    raise T3kError("no-lite")


def get_irs(pick, chosen):
    """Downloads the chosen IR models of a picked tone. Returns the .wav paths."""
    paths = [download(pick["token"], m, pick["folder"], ".wav") for m in chosen]
    if paths:
        write_sidecar(pick["folder"], pick["tone"], paths)
    return paths

