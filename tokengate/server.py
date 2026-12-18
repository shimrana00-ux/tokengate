import hashlib
import json
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

DB_PATH = os.environ.get("TOKENGATE_DB", "tokengate.db")
MAX_BODY_BYTES = int(os.environ.get("TOKENGATE_MAX_BODY_BYTES", "65536"))
PII_RE = re.compile(r"(\b\d{3}-\d{2}-\d{4}\b|sk-[a-zA-Z0-9]{10,})")


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_key(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def init_db():
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
        conn = connect()
        conn.executescript(f.read())
        bootstrap = os.environ.get("TOKENGATE_BOOTSTRAP_API_KEY")
        tenant = os.environ.get("TOKENGATE_BOOTSTRAP_TENANT", "default")
        if bootstrap:
            conn.execute(
                "INSERT OR IGNORE INTO tenants (id, plan, daily_budget_usd) VALUES (?, 'starter', 50.0)",
                (tenant,)
            )
            conn.execute(
                "INSERT OR IGNORE INTO api_keys (key_hash, tenant_id, label) VALUES (?, ?, 'bootstrap')",
                (hash_key(bootstrap), tenant)
            )
        conn.commit()
        conn.close()


class TokenGateHandler(BaseHTTPRequestHandler):
    server_version = "TokenGate"

    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _authenticate(self):
        scheme, _, key = self.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not key.strip():
            self._send(401, {"error": "unauthorized"})
            return None
        conn = connect()
        row = conn.execute(
            "SELECT tenant_id FROM api_keys WHERE key_hash = ? AND revoked = 0",
            (hash_key(key.strip()),)
        ).fetchone()
        conn.close()
        if row is None:
            self._send(401, {"error": "unauthorized"})
            return None
        return row["tenant_id"]

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if path == "/v1/logs":
            tenant = self._authenticate()
            if tenant is None:
                return
            conn = connect()
            rows = conn.execute(
                "SELECT tenant_id, routed_model, status, cost_usd, saved_usd, created_at "
                "FROM request_logs WHERE tenant_id = ? ORDER BY id DESC LIMIT 100",
                (tenant,)
            ).fetchall()
            conn.close()
            return self._send(200, {"logs": [dict(row) for row in rows]})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if urlparse(self.path).path != "/v1/route":
            return self._send(404, {"error": "not_found"})
        tenant = self._authenticate()
        if tenant is None:
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._send(400, {"error": "invalid_content_length"})
        if length < 0 or length > MAX_BODY_BYTES:
            return self._send(413, {"error": "payload_too_large"})
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self._send(400, {"error": "invalid_json"})
        if not isinstance(data, dict):
            return self._send(400, {"error": "json_object_required"})
        prompt, tier = data.get("prompt"), data.get("tier", "auto")
        if not isinstance(prompt, str) or not prompt.strip():
            return self._send(400, {"error": "prompt_required"})
        if tier not in ("auto", "fast", "frontier"):
            return self._send(400, {"error": "invalid_tier"})

        conn = connect()
        # Serialize budget checks and writes so concurrent requests cannot overspend.
        conn.execute("BEGIN IMMEDIATE")
        tenant_row = conn.execute(
            "SELECT daily_budget_usd, pii_mode FROM tenants WHERE id = ?", (tenant,)
        ).fetchone()
        if tenant_row is None:
            conn.close()
            return self._send(403, {"error": "tenant_not_configured"})

        if PII_RE.search(prompt) and tenant_row["pii_mode"] == "block":
            status, model, cost, saved = "BLOCKED", "guardrail-pii", 0.0, 0.0
        else:
            frontier = tier == "frontier" or (tier == "auto" and len(prompt) > 220)
            model, cost = ("frontier-pro", 0.0060) if frontier else ("fast-mini-v2", 0.0004)
            spent = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM request_logs "
                "WHERE tenant_id = ? AND status = 'ROUTED' AND date(created_at) = date('now')",
                (tenant,)
            ).fetchone()["total"]
            if spent + cost > tenant_row["daily_budget_usd"]:
                conn.close()
                return self._send(429, {"error": "daily_budget_exceeded"})
            status, saved = "ROUTED", max(0.0, 0.0060 - cost)

        conn.execute(
            "INSERT INTO request_logs (tenant_id, routed_model, status, cost_usd, saved_usd) "
            "VALUES (?, ?, ?, ?, ?)", (tenant, model, status, cost, saved)
        )
        conn.commit()
        conn.close()
        return self._send(200, {
            "status": status, "model": model, "cost_usd": cost, "saved_usd": saved
        })


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "8080"))
    print(f"TokenGate API listening on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), TokenGateHandler).serve_forever()
