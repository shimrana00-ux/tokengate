import hashlib
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import server


class TestTokenGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.tmp.close()
        self.previous_db = server.DB_PATH
        server.DB_PATH = self.tmp.name
        conn = sqlite3.connect(server.DB_PATH)
        conn.executescript(open(os.path.join(os.path.dirname(server.__file__), "schema.sql"), encoding="utf-8").read())
        conn.execute("INSERT INTO tenants (id, daily_budget_usd) VALUES ('tenant-a', 1.0)")
        conn.execute("INSERT INTO tenants (id, daily_budget_usd) VALUES ('tenant-b', 2.0)")
        conn.execute(
            "INSERT INTO api_keys (key_hash, tenant_id, label) VALUES (?, 'tenant-a', 'test')",
            (hashlib.sha256(b"valid-test-key").hexdigest(),),
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        server.DB_PATH = self.previous_db
        if os.path.exists(self.tmp.name):
            os.remove(self.tmp.name)

    def test_pii_regex_catches_secrets_and_ssn(self):
        self.assertIsNotNone(server.PII_RE.search("My SSN is 123-45-6789"))
        self.assertIsNotNone(server.PII_RE.search("Key: sk-abc1234567890xyz"))
        self.assertIsNone(server.PII_RE.search("Summarize this support ticket."))

    def test_api_key_resolves_only_its_tenant(self):
        tenant = server.resolve_tenant("valid-test-key")
        self.assertEqual(tenant[0], "tenant-a")
        self.assertIsNone(server.resolve_tenant("wrong-key"))

    def test_revoked_key_is_rejected(self):
        conn = sqlite3.connect(server.DB_PATH)
        conn.execute("UPDATE api_keys SET revoked = 1")
        conn.commit()
        conn.close()
        self.assertIsNone(server.resolve_tenant("valid-test-key"))

    def test_budget_check_and_record_are_atomic_and_enforce_cap(self):
        self.assertTrue(server.record_request_within_budget(
            "tenant-a", 1.0, "fast-mini-v2", "ROUTED", 0.75, 0.0
        ))
        self.assertFalse(server.record_request_within_budget(
            "tenant-a", 1.0, "frontier-pro", "ROUTED", 0.50, 0.0
        ))
        self.assertAlmostEqual(server.daily_spend("tenant-a"), 0.75)

    def test_daily_spend_is_scoped_to_tenant(self):
        conn = sqlite3.connect(server.DB_PATH)
        conn.execute(
            "INSERT INTO request_logs (tenant_id, routed_model, status, cost_usd, saved_usd) VALUES ('tenant-a', 'fast', 'ROUTED', 0.25, 0)",
        )
        conn.execute(
            "INSERT INTO request_logs (tenant_id, routed_model, status, cost_usd, saved_usd) VALUES ('tenant-b', 'fast', 'ROUTED', 1.50, 0)",
        )
        conn.commit()
        conn.close()
        self.assertAlmostEqual(server.daily_spend("tenant-a"), 0.25)
        self.assertAlmostEqual(server.daily_spend("tenant-b"), 1.50)


if __name__ == "__main__":
    unittest.main()
