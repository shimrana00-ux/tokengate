import hashlib
import hmac
import json
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_PATH = os.environ.get("TOKENGATE_DB", "tokengate.db")
MAX_BODY_BYTES = 64 * 1024
PII_RE = re.compile(r"(\b\d{3}-\d{2}-\d{4}\b|sk-[a-zA-Z0-9]{10,})")


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = connect_db()
    try:
        with open(os.path.join(os.path.dirname(__file__), "schema.sql"), "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        tenant_id = os.environ.get("TOKENGATE_DEFAULT_TENANT", "acme_prod")
        conn.execute(
            "INSERT OR IGNORE INTO tenants (id, plan, daily_budget_usd) VALUES (?, 'pro', 50.0)",
            (tenant_id,),
        )
        bootstrap_key = os.environ.get("TOKENGATE_API_KEY")
        if bootstrap_key:
            key_hash = hashlib.sha256(bootstrap_key.encode("utf-8")).hexdigest()
            conn.execute(
                "INSERT OR IGNORE INTO api_keys (key_hash, tenant_id, label) VALUES (?, ?, 'environment bootstrap key')",
                (key_hash, tenant_id),
            )
        conn.commit()
    finally:
        conn.close()


def resolve_tenant(api_key):
    if not api_key or len(api_key) > 512:
        return None
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    conn = connect_db()
    try:
        row = conn.execute(
            """SELECT t.id, t.daily_budget_usd
               FROM api_keys k JOIN tenants t ON t.id = k.tenant_id
               WHERE k.key_hash = ? AND k.revoked = 0""",
            (key_hash,),
        ).fetchone()
        return row
    finally:
        conn.close()


def daily_spend(tenant_id):
    conn = connect_db()
    try:
        row = conn.execute(
            """SELECT COALESCE(SUM(cost_usd), 0)
               FROM request_logs
               WHERE tenant_id = ? AND date(created_at) = date('now')""",
            (tenant_id,),
        ).fetchone()
        return float(row[0])
    finally:
        conn.close()


def record_request_within_budget(tenant_id, budget, model, status, cost, saved):
    """Atomically check and record spend so concurrent requests cannot overrun the cap."""
    conn = connect_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """SELECT COALESCE(SUM(cost_usd), 0)
               FROM request_logs
               WHERE tenant_id = ? AND date(created_at) = date('now')""",
            (tenant_id,),
        ).fetchone()
        if float(row[0]) + cost > float(budget):
            conn.rollback()
            return False
        conn.execute(
            """INSERT INTO request_logs
               (tenant_id, routed_model, status, cost_usd, saved_usd)
               VALUES (?, ?, ?, ?, ?)""",
            (tenant_id, model, status, cost, saved),
        )
        conn.commit()
        return True
    finally:
        conn.close()


class TokenGateHandler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authenticated_tenant(self):
        header = self.headers.get("Authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return None
        return resolve_tenant(token.strip())

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok"})
        if self.path != "/v1/logs":
            return self._send(404, {"error": "not_found"})

        tenant = self._authenticated_tenant()
        if not tenant:
            return self._send(401, {"error": "unauthorized"})
        conn = connect_db()
        try:
            rows = conn.execute(
                """SELECT routed_model, status, cost_usd, saved_usd, created_at
                   FROM request_logs WHERE tenant_id = ?
                   ORDER BY id DESC LIMIT 100""",
                (tenant[0],),
            ).fetchall()
        finally:
            conn.close()
        return self._send(200, {"logs": rows})

    def do_POST(self):
        if self.path != "/v1/route":
            return self._send(404, {"error": "not_found"})
        tenant = self._authenticated_tenant()
        if not tenant:
            return self._send(401, {"error": "unauthorized"})

        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except (TypeError, ValueError):
            return self._send(400, {"error": "invalid_content_length"})
        if length < 0 or length > MAX_BODY_BYTES:
            return self._send(413, {"error": "request_too_large"})
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self._send(400, {"error": "invalid_json"})
        if not isinstance(data, dict):
            return self._send(400, {"error": "invalid_payload"})

        prompt = data.get("prompt", "")
        tier = data.get("tier", "auto")
        if not isinstance(prompt, str) or not prompt.strip():
            return self._send(400, {"error": "prompt_required"})
        if len(prompt) > 20000:
            return self._send(413, {"error": "prompt_too_large"})
        if tier not in ("auto", "fast", "frontier"):
            return self._send(400, {"error": "invalid_tier"})

        if PII_RE.search(prompt):
            status, model, cost, saved = "BLOCKED", "guardrail-pii", 0.0, 0.0
        elif tier == "frontier" or (tier == "auto" and len(prompt) > 220):
            status, model, cost, saved = "ROUTED", "frontier-pro", 0.0060, 0.0
        else:
            status, model, cost, saved = "ROUTED", "fast-mini-v2", 0.0004, 0.0056

        tenant_id, budget = tenant
        if not record_request_within_budget(tenant_id, budget, model, status, cost, saved):
            return self._send(429, {"error": "daily_budget_exceeded"})
        return self._send(200, {"status": status, "model": model, "cost_usd": cost, "saved_usd": saved})


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "8080"))
    print(f"TokenGate API listening on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), TokenGateHandler).serve_forever()
