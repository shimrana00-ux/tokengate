import json
import urllib.request

class TokenGateClient:
    def __init__(self, api_key: str, base_url: str = "http://localhost:8080"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def route(self, prompt: str, tenant: str = "acme_prod", tier: str = "auto") -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/v1/route",
            data=json.dumps({"prompt": prompt, "tenant": tenant, "tier": tier}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
