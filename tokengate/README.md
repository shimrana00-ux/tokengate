# TokenGate — LLM Cost Router & PII Guardrail Proxy

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Cut LLM API spend by up to 85% and block leaked secrets/PII before they leave your network.**

TokenGate sits in front of your AI calls, automatically routing simple tasks to fast, low-cost models while escalating complex reasoning to frontier models—with built-in SQLite telemetry, per-tenant budget caps, and zero external dependencies.

## Features
- **Smart Complexity Routing:** Routes short/classification prompts to `fast-mini-v2` (\$0.0004) and complex prompts to `frontier-pro` (\$0.0060).
- **PII & Secret Guardrail:** Blocks prompts containing SSNs or API keys (`sk-...`) before they hit external providers.
- **Zero-Dependency Core:** Pure Python 3 standard library + SQLite backend + standalone HTML dashboard (`frontend/index.html`).
- **Drop-In SDK & Docker:** Ready for local testing or 1-command container deployment.

## Quick Start (60 Seconds)
```bash
# 1. Start the API server
python3 server.py

# 2. Test routing via curl
curl -X POST http://localhost:8080/v1/route \
  -H "Content-Type: application/json" \
  -d '{"tenant":"acme_prod","prompt":"Summarize this ticket"}'
```

Or run with Docker:
```bash
docker compose up --build
```

## Run Tests
```bash
python3 -m unittest discover -s tests -v
```

## License
MIT © 2026
