# Osmosis — Knowledge-to-Lifestyle Compiler

> **Status:** Act I (Pre-Production Foundation & Harness)  
> **Primary Model:** Gemini 4 Carbon (via thin provider adapter / LiteLLM, with `MOCK_AI=true` deterministic test mode)

Osmosis ingests actionable claims from social media links, threads, podcasts, books, and PDFs; checks for semantic duplicates and protocol contradictions against a user's personal knowledge library; grounds empirical claims through domain-aware validation gates; and compiles human-approved actions into circadian daily routines governed by cognitive load budgets.

## Quickstart (Act I Skeleton — `MOCK_AI=true`)

### Prerequisites
- Python `3.12` + [`uv`](https://docs.astral.sh/uv/)
- Node.js `22+` + `npm`
- GNU `make`

### Setup & Run
```bash
cp .env.example .env
make setup
make ci
make dev-lite
```

- **Web App:** `http://127.0.0.1:3000`
- **AI Engine API Health:** `http://127.0.0.1:8000/health`

## Documentation & Behind-the-Scenes (BTS) Logs
- [Scoping Note](docs/scoping.md) — Target user, JTBD, non-goals, quantitative launch & rollback gates.
- [Build Journal](docs/build-journal.md) — Chronological engineering log updated continuously.
- [Metrics Ledger](docs/metrics-ledger.md) — Verified latency, cost, and evaluation benchmarks (zero fabricated numbers).
- [Learning Log](docs/learning-log.md) — Debugging root causes, architectural lessons, and systems engineering notes.
- [ADR-001: Gemini 4 Carbon Thin Provider Adapter](docs/adr/ADR-001-gemini-4-carbon-adapter.md)
- [AGENTS.md](AGENTS.md) — Coding-agent safety boundaries and repository harness rules.
