"""Records a real screen video of app.py running the live pipeline on the 5 demo cases.
Usage: SIE_API_KEY_FILE=... python record_live.py   (writes demo_live.webm)"""
import subprocess, time, os, sys, shutil, urllib.request
from playwright.sync_api import sync_playwright
srv = subprocess.Popen([os.environ.get("APP_PY", sys.executable), "app.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: urllib.request.urlopen("http://127.0.0.1:8808/api/cases"); break
    except Exception: time.sleep(1)
CAP = "document.getElementById('cap')||document.body.insertAdjacentHTML('beforeend','<div id=cap style=\"position:fixed;left:0;right:0;bottom:0;background:#000c;color:#fff;padding:10px 24px;font:16px system-ui;z-index:9\"></div>');document.getElementById('cap').textContent="
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1280, "height": 760}, record_video_dir="/tmp/vid", record_video_size={"width": 1280, "height": 760})
        pg = ctx.new_page(); pg.goto("http://127.0.0.1:8808/")
        caps = ["Text, English: both items matched, order waits for owner approval", "Hinglish: 'Tata' is only a brand, so it asks instead of guessing",
                "Hindi voice note: Whisper garbles the brand, still matched", "PDF: one item is not in the catalogue, so no guess", "Photo of a handwritten list: held by the credit-limit rule"]
        pg.wait_for_timeout(1500)
        for i, c in enumerate(caps):
            pg.evaluate(CAP + repr("Live on SIE, case %d of 5. %s" % (i + 1, c)))
            pg.click("#c%d" % i)
            pg.wait_for_selector("text=6. Reply, after the guard check", timeout=90000)
            pg.wait_for_timeout(900)
            for y in (0, 500, 1100, 99999):
                pg.evaluate("window.scrollTo({top:%d,behavior:'smooth'})" % y); pg.wait_for_timeout(1300)
            pg.wait_for_timeout(800)
        pg.evaluate(CAP + repr("Under 0.1 cent of SIE inference per order. Synthetic data, mock approval: nothing here moves money."))
        pg.wait_for_timeout(2500)
        v = pg.video.path(); ctx.close(); b.close()
    shutil.copy(v, "demo_live.webm"); print("saved", v)
finally:
    srv.terminate()
