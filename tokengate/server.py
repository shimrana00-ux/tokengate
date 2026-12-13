import hashlib
import json
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer

DB_PATH = os.environ.get("TOKENGATE_DB", "tokengate.db")
PII_RE = re.compile(r"(\b\d{3}-\d{2}-\d{4}\b|sk-[a-zA-Z0-9]{10,})")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), "r") as f:
        conn.executescript(f.read())
    conn.execute("INSERT OR IGNORE INTO tenants (id, plan, daily_budget_usd) VALUES ('acme_prod', 'pro', 50.0)")
    conn.commit()
    conn.close()

class TokenGateHandler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok"})
        if self.path == "/v1/logs":
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute("SELECT tenant_id, routed_model, status, cost_usd, saved_usd, created_at FROM request_logs ORDER BY id DESC LIMIT 100").fetchall()
            conn.close()
            return self._send(200, {"logs": rows})
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/route":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        data = json.loads(self.rfile.read(length) or b"{}")
        prompt = str(data.get("prompt", ""))
        tenant = str(data.get("tenant", "acme_prod"))
        tier = str(data.get("tier", "auto"))

        if PII_RE.search(prompt):
            status, model, cost, saved = "BLOCKED", "guardrail-pii", 0.0, 0.0
        elif tier == "frontier" or (tier == "auto" and len(prompt) > 220):
            status, model, cost, saved = "ROUTED", "frontier-pro", 0.0060, 0.0
        else:
            status, model, cost, saved = "ROUTED", "fast-mini-v2", 0.0004, 0.0056

        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO request_logs (tenant_id, routed_model, status, cost_usd, saved_usd) VALUES (?, ?, ?, ?, ?)",
            (tenant, model, status, cost, saved)
        )
        conn.commit()
        conn.close()
        self._send(200, {"status": status, "model": model, "cost_usd": cost, "saved_usd": saved})

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "8080"))
    print(f"TokenGate API listening on :{port}")
    HTTPServer(("0.0.0.0", port), TokenGateHandler).serve_forever()
