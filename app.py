"""Tiny local web UI over the real pipeline. Every click runs orderdesk.Desk.process live against SIE.
Usage: SIE_API_KEY_FILE=... python app.py   then open http://127.0.0.1:8808"""
import json, glob, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import orderdesk as od
HERE = Path(__file__).parent
CASES = sorted(glob.glob(str(HERE / "samples/case*")))
desk = od.Desk()
PAGE = (HERE / "ui.html").read_text()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ct):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/": return self.send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/cases":
            return self.send(200, json.dumps([Path(c).name for c in CASES]), "application/json")
        if u.path == "/api/run":
            i = int(parse_qs(u.query)["i"][0])
            return self.send(200, json.dumps(desk.process(CASES[i]), ensure_ascii=False), "application/json; charset=utf-8")
        if u.path.startswith("/sample/"):
            p = HERE / "samples" / Path(u.path).name
            if p.exists():
                ct = {".jpg": "image/jpeg", ".mp3": "audio/mpeg", ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8"}.get(p.suffix, "application/octet-stream")
                return self.send(200, p.read_bytes(), ct)
        self.send(404, "not found", "text/plain")
if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8808), H).serve_forever()
