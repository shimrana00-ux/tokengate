import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import server

class TestTokenGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.tmp.close()
        server.DB_PATH = self.tmp.name
        server.init_db()

    def tearDown(self):
        if os.path.exists(self.tmp.name):
            os.remove(self.tmp.name)

    def test_pii_regex_catches_secrets_and_ssn(self):
        self.assertIsNotNone(server.PII_RE.search("My SSN is 123-45-6789"))
        self.assertIsNotNone(server.PII_RE.search("Key: sk-abc1234567890xyz"))
        self.assertIsNone(server.PII_RE.search("Summarize this support ticket."))

if __name__ == "__main__":
    unittest.main()
