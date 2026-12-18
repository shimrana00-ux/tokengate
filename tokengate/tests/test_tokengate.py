import hashlib
import os
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import server


class TestTokenGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.tmp.close()
        server.DB_PATH = self.tmp.name
        server.init_db()
        self.api_key = "tg_test_only_do_not_use"
        conn = server.connect()
        conn.execute("INSERT INTO tenants (id, plan, daily_budget_usd) VALUES (?, ?, ?)",
                     ("test-tenant", "starter", 1.0))
        conn.execute("INSERT INTO api_keys (key_hash, tenant_id, label) VALUES (?, ?, ?)",
                     (hashlib.sha256(self.api_key.encode()).hexdigest(), "test-tenant", "test"))
        conn.commit()
        conn.close()
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.TokenGateHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        os.remove(self.tmp.name)

    def request(self, method, path, body=None, key=None):
        import json
        conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        payload = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        result = response.status, response.read()
        conn.close()
        return result

    def test_health_is_public(self):
        self.assertEqual(self.request("GET", "/health")[0], 200)

    def test_route_requires_auth(self):
        self.assertEqual(self.request("POST", "/v1/route", {"prompt": "hello"})[0], 401)

    def test_authenticated_tenant_cannot_be_overridden_by_request(self):
        status, _ = self.request("POST", "/v1/route",
                                 {"prompt": "hello", "tenant": "other"}, self.api_key)
        self.assertEqual(status, 200)
        conn = server.connect()
        row = conn.execute("SELECT tenant_id FROM request_logs").fetchone()
        conn.close()
        self.assertEqual(row["tenant_id"], "test-tenant")

    def test_pii_is_blocked(self):
        status, body = self.request("POST", "/v1/route",
                                    {"prompt": "SSN 123-45-6789"}, self.api_key)
        self.assertEqual(status, 200)
        self.assertIn(b'"BLOCKED"', body)

    def test_invalid_payload_and_tier_are_rejected(self):
        self.assertEqual(self.request("POST", "/v1/route", [], self.api_key)[0], 400)
        self.assertEqual(self.request("POST", "/v1/route",
                                      {"prompt": "hello", "tier": "bad"}, self.api_key)[0], 400)

    def test_logs_require_auth(self):
        self.assertEqual(self.request("GET", "/v1/logs")[0], 401)
        self.assertEqual(self.request("GET", "/v1/logs", key=self.api_key)[0], 200)

    def test_revoked_api_key_is_rejected(self):
        conn = server.connect()
        conn.execute("UPDATE api_keys SET revoked = 1 WHERE tenant_id = ?", ("test-tenant",))
        conn.commit()
        conn.close()
        self.assertEqual(self.request("GET", "/v1/logs", key=self.api_key)[0], 401)

    def test_daily_budget_is_enforced(self):
        conn = server.connect()
        conn.execute("UPDATE tenants SET daily_budget_usd = ? WHERE id = ?", (0.0001, "test-tenant"))
        conn.commit()
        conn.close()
        status, body = self.request(
            "POST", "/v1/route", {"prompt": "hello", "tier": "fast"}, self.api_key
        )
        self.assertEqual(status, 429)
        self.assertIn(b"daily_budget_exceeded", body)
        conn = server.connect()
        count = conn.execute("SELECT COUNT(*) FROM request_logs").fetchone()[0]
        conn.close()
        self.assertEqual(count, 0)

    def test_logs_are_scoped_to_authenticated_tenant(self):
        second_key = "tg_second_test_key_only"
        conn = server.connect()
        conn.execute("INSERT INTO tenants (id, plan, daily_budget_usd) VALUES (?, ?, ?)",
                     ("second-tenant", "starter", 1.0))
        conn.execute("INSERT INTO api_keys (key_hash, tenant_id, label) VALUES (?, ?, ?)",
                     (hashlib.sha256(second_key.encode()).hexdigest(), "second-tenant", "second"))
        conn.commit()
        conn.close()
        self.request("POST", "/v1/route", {"prompt": "hello"}, self.api_key)
        status, body = self.request("GET", "/v1/logs", key=second_key)
        self.assertEqual(status, 200)
        self.assertIn(b'"logs": []', body)


if __name__ == "__main__":
    unittest.main()
