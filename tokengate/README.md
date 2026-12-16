# TokenGate

TokenGate is an early-stage, self-hostable API gateway prototype for prompt routing, basic PII/secret pattern blocking, per-tenant request logs, and daily spend limits.

> **Status: prototype / not production-ready.** The current router chooses between illustrative model labels and fixed example costs. It does not yet call real model providers, measure actual token usage, or bill customers. The browser dashboard is a local simulator; its generated demo keys and saved data are not connected to the API.

## Current capabilities

- Bearer API-key authentication. Only SHA-256 key hashes are stored.
- Tenant identity is derived from the authenticated API key, not trusted from request JSON.
- Basic SSN and API-key-pattern blocking.
- Tenant-scoped request logs.
- Daily budget guardrail using the configured estimated request costs.
- SQLite persistence and Docker Compose support.

## Requirements

- Python 3.10+
- No third-party Python packages for the API or tests.
- Docker Compose is optional.

## Local setup

Run commands from the `tokengate/` directory:

```bash
export TOKENGATE_BOOTSTRAP_TENANT="my-tenant"
export TOKENGATE_BOOTSTRAP_API_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
printf 'Save this API key securely: %s\\n' "$TOKENGATE_BOOTSTRAP_API_KEY"
python3 server.py
```

The bootstrap key is hashed and inserted at startup. Keep the plaintext key in a password manager or secret manager. Do not commit it to Git. To rotate it, provision a new key hash in the `api_keys` table and revoke the old key.

Health check:

```bash
curl http://localhost:8080/health
```

Authenticated routing request:

```bash
curl -X POST http://localhost:8080/v1/route \\
  -H "Authorization: Bearer $TOKENGATE_BOOTSTRAP_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"prompt":"Summarize this support ticket","tier":"auto"}'
```

Authenticated logs:

```bash
curl http://localhost:8080/v1/logs \\
  -H "Authorization: Bearer $TOKENGATE_BOOTSTRAP_API_KEY"
```

## Docker Compose

From the `tokengate/` directory, set a strong key and start the service:

```bash
export TOKENGATE_BOOTSTRAP_API_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
docker compose up --build
```

The database is persisted in a named Docker volume. The API is exposed on port 8080 by default.

## Tests

From the `tokengate/` directory:

```bash
python3 -m unittest discover -s tests -v
```

## Important limitations before commercial launch

1. Add real provider adapters and server-side provider credential management.
2. Replace illustrative model prices with provider pricing and actual token usage.
3. Add robust PII detection/redaction, not only simple regular expressions.
4. Implement key creation, rotation, and revocation workflows.
5. Add rate limiting, request timeouts, structured operational monitoring, and production-grade deployment configuration.
6. Review privacy, retention, security, and legal requirements before processing customer prompts.

The current dashboard at `frontend/index.html` is a standalone visual simulator, not a production control panel.

## License

MIT. See [LICENSE](LICENSE).
