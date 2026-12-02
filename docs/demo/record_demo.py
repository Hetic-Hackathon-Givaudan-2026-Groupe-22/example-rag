"""Capture d'écran réaliste : Chrome avec barre d'adresse, vrai curseur (XTest), enregistrement x11grab."""
import json, os, time, subprocess, random, math
from pathlib import Path
from playwright.sync_api import sync_playwright
from Xlib import X, XK, display
from Xlib.ext import xtest

DEMO = Path(__file__).parent; PKG = DEMO / "package"; BASE = "http://127.0.0.1:8004"
W, H = 1600, 900
d = display.Display(os.environ["DISPLAY"])

def mv(x, y, dur=None):
    p = d.screen().root.query_pointer(); x0, y0 = p.root_x, p.root_y
    dist = math.hypot(x - x0, y - y0); dur = dur or min(0.9, 0.25 + dist / 1800)
    n = max(8, int(dur * 60))
    for i in range(1, n + 1):
        t = i / n; e = t * t * (3 - 2 * t)
        xtest.fake_input(d, X.MotionNotify, x=int(x0 + (x - x0) * e + math.sin(t * math.pi) * 6), y=int(y0 + (y - y0) * e)); d.sync(); time.sleep(dur / n)
def click(): xtest.fake_input(d, X.ButtonPress, 1); d.sync(); time.sleep(0.08); xtest.fake_input(d, X.ButtonRelease, 1); d.sync()
def wheel(ticks, down=True, pause=0.035):
    b = 5 if down else 4
    for _ in range(ticks): xtest.fake_input(d, X.ButtonPress, b); xtest.fake_input(d, X.ButtonRelease, b); d.sync(); time.sleep(pause + random.random() * 0.03)
SHIFT = d.keysym_to_keycode(XK.string_to_keysym("Shift_L"))
def key(name, shift=False):
    kc = d.keysym_to_keycode(XK.string_to_keysym(name))
    if shift: xtest.fake_input(d, X.KeyPress, SHIFT)
    xtest.fake_input(d, X.KeyPress, kc); xtest.fake_input(d, X.KeyRelease, kc)
    if shift: xtest.fake_input(d, X.KeyRelease, SHIFT)
    d.sync()
NAMES = {".": "period", ":": ("colon", True), "/": "slash", "_": ("underscore", True), "-": "minus"}
def xtype(s):
    for ch in s:
        k = NAMES.get(ch, ch); sh = False
        if isinstance(k, tuple): k, sh = k
        key(k, sh); time.sleep(0.05 + random.random() * 0.08)

def screen_xy(page, loc, fx=0.5, fy=0.5):
    r = loc.bounding_box()
    off = page.evaluate("({x: window.screenX + (window.outerWidth - window.innerWidth)/2, y: window.screenY + window.outerHeight - window.innerHeight})")
    return int(off["x"] + r["x"] + r["width"] * fx), int(off["y"] + r["y"] + r["height"] * fy)
def visible(page, loc, margin=120):
    r = loc.bounding_box(); vh = page.evaluate("window.innerHeight")
    if r and margin <= r["y"] <= vh - margin - min(r["height"], 200): return
    p = d.screen().root.query_pointer(); mv(18, max(200, min(800, p.root_y)), 0.35)
    for _ in range(60):
        r = loc.bounding_box(); vh = page.evaluate("window.innerHeight")
        if r and margin <= r["y"] <= vh - margin - min(r["height"], 200): return
        wheel(2, down=(r is None or r["y"] > vh - margin - min(r["height"], 200)))
        time.sleep(0.15)
def go_click(page, loc, fx=0.5, fy=0.5):
    visible(page, loc); time.sleep(0.2); mv(*screen_xy(page, loc, fx, fy)); time.sleep(0.15 + random.random() * 0.2); click()

def block(page, method, path):
    return page.locator(".opblock", has=page.locator(f".opblock-summary-path[data-path='{path}']")).filter(
        has=page.locator(f".opblock-summary-method:text-is('{method.upper()}')")).first
def open_op(page, method, path):
    blk = block(page, method, path)
    for _ in range(3):
        go_click(page, blk.locator(".opblock-summary-path").first); time.sleep(1.0)
        if blk.locator("button.try-out__btn").count(): break
    go_click(page, blk.locator("button.try-out__btn")); time.sleep(0.8); return blk
def run(page, blk, lire=3.0):
    go_click(page, blk.locator("button.execute")); blk.locator(".live-responses-table").first.wait_for(timeout=20000); time.sleep(0.8)
    visible(page, blk.locator(".curl-command").first, 90); time.sleep(1.8)          # requête (curl + URL)
    visible(page, blk.locator(".live-responses-table .response-col_description").first, 90); time.sleep(lire)  # réponse
def set_body(page, blk, payload):
    ta = blk.locator("textarea.body-param__text").first
    go_click(page, ta, 0.4, 0.2); time.sleep(0.3)
    page.keyboard.press("Control+A"); time.sleep(0.3)
    ta.fill(json.dumps(payload, ensure_ascii=False, indent=2)); ta.evaluate("e => { e.scrollTop = 0 }"); time.sleep(1.8)
def close(page, blk): go_click(page, blk.locator(".opblock-summary-path").first); time.sleep(0.8)

ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "x11grab", "-draw_mouse", "1", "-framerate", "25", "-video_size", f"{W}x{H}",
                       "-i", os.environ["DISPLAY"], "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", str(DEMO / "raw3.mp4")], stdin=subprocess.PIPE)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=False, ignore_default_args=["--enable-automation"],
                              args=["--no-sandbox", "--test-type", "--window-position=0,0", f"--window-size={W},{H}", "--no-first-run", "--lang=fr-FR",
                                    "--disable-features=Translate,PasswordLeakDetection", "--hide-crash-restore-bubble"])
        ctx = b.new_context(no_viewport=True, locale="fr-FR")
        ctx.route("https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js", lambda r: r.fulfill(path=str(PKG / "swagger-ui-bundle.js"), content_type="application/javascript"))
        ctx.route("https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css", lambda r: r.fulfill(path=str(PKG / "swagger-ui.css"), content_type="text/css"))
        ctx.route("https://fastapi.tiangolo.com/img/favicon.png", lambda r: r.fulfill(status=204, body=""))
        page = ctx.new_page(); time.sleep(1.5)
        # tape l'adresse dans la barre d'adresse
        mv(420, 52, 0.8); click(); time.sleep(0.4); xtype("127.0.0.1:8004/docs"); time.sleep(0.4); key("Return")
        page.wait_for_selector(".opblock", timeout=20000); time.sleep(2.5)
        mv(700, 400, 0.6); time.sleep(0.8)

        for path, lire in [("/v2/health", 2.0), ("/v2/model", 2.5), ("/v2/metrics", 3.0)]:
            blk = open_op(page, "get", path); run(page, blk, lire); close(page, blk)
        blk = open_op(page, "get", "/v2/references"); run(page, blk, 2.5); close(page, blk)

        blk = open_op(page, "post", "/v2/predict")
        for f in ["lot2_kimchi.json", "lot2_sushi_bake.json", "lot2_tteokbokki.json", "lot2_unicorn_latte.json"]:
            set_body(page, blk, json.loads((DEMO / f).read_text())); run(page, blk, 3.0)
        set_body(page, blk, {"topic_id": "test_world", "observations": [{"zone": "WORLD", "mois": "2024-01", "indice_0_100": 50}]}); run(page, blk, 3.0)
        set_body(page, blk, json.loads((DEMO / "lot2_hot_cocoa_bomb.json").read_text())); run(page, blk, 3.0)
        close(page, blk)

        blk = open_op(page, "get", "/v2/cases")
        for t in ["dalgona_coffee", "matcha"]:
            inp = blk.locator("input[placeholder='topic_id']"); go_click(page, inp); time.sleep(0.2)
            page.keyboard.press("Control+A"); xtype(t); time.sleep(0.6); run(page, blk, 3.0)
        time.sleep(1.5)
        ctx.close(); b.close()
finally:
    ff.communicate(b"q", timeout=60)
