"""Dashboard server + Solana Actions (Blinks) metadata endpoint.

GET /                              dashboard (demo fixture, or ?coin=<id> live)
GET /api/report?coin=<id>          JSON evidence bundle
GET /api/actions/diligence?mint=   Solana Action metadata (read-only info action)
GET /actions.json                  Actions rules file
No wallet signing, no transactions, no funds — the Action only links to a
read-only due-diligence report.
"""
from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

def make_handler(report_fn):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def _send(self, code, body, ctype="application/json"):
            raw = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(raw)
        def do_OPTIONS(self):
            self._send(204, b"")
        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            host = self.headers.get("Host", "localhost")
            base = f"http://{host}"
            try:
                if u.path == "/actions.json":
                    self._send(200, json.dumps({"rules": [
                        {"pathPattern": "/api/actions/**", "apiPath": "/api/actions/**"}]}))
                elif u.path == "/api/actions/diligence":
                    mint = (q.get("mint") or [""])[0]
                    self._send(200, json.dumps({
                        "type": "action",
                        "icon": f"{base}/icon.svg",
                        "title": "TailScope due diligence",
                        "description": ("Grounded risk memo for a Solana token: CoinGecko market "
                                        "data + Solana mint/holder checks. Read-only; no transaction."),
                        "label": "Run due diligence",
                        "links": {"actions": [{
                            "type": "external-link",
                            "label": "Open TailScope report",
                            "href": f"{base}/?mint={mint}" if mint else f"{base}/",
                        }]},
                    }))
                elif u.path == "/icon.svg":
                    self._send(200, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                                    '<rect width="100" height="100" rx="20" fill="#0b1220"/>'
                                    '<circle cx="50" cy="50" r="26" fill="none" stroke="#22c55e" stroke-width="8"/></svg>',
                               "image/svg+xml")
                elif u.path == "/api/report":
                    from .report import evidence_json
                    self._send(200, evidence_json(report_fn((q.get("coin") or [None])[0],
                                                            (q.get("mint") or [None])[0])))
                elif u.path == "/":
                    from .report import render_html
                    self._send(200, render_html(report_fn((q.get("coin") or [None])[0],
                                                          (q.get("mint") or [None])[0])),
                               "text/html; charset=utf-8")
                else:
                    self._send(404, json.dumps({"error": "not found"}))
            except Exception as e:
                self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}))
    return Handler

def serve(report_fn, host="127.0.0.1", port=8765):
    server = ThreadingHTTPServer((host, port), make_handler(report_fn))
    print(f"TailScope dashboard: http://{host}:{port}/  (Ctrl-C to stop)")
    print(f"Solana Action metadata: http://{host}:{port}/api/actions/diligence?mint=<mint>")
    server.serve_forever()
