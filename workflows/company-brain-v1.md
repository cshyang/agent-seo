# Company Brain V1

A company brain is a small two-file knowledge layer: `FACTS.yaml` (what is
known) and `SOURCES.yaml` (the evidence). The files are the truth; any
embedding or knowledge-graph tooling (e.g., Cognee) is optional and never
authoritative.

## Scope separation

One brain per scope, three kinds:

- **client** — one client business (`visibility: private` by default).
- **market** — a market or category view (`shared`/`public` so clients can cite it).
- **playbook** — reusable operating method (`shared`/`public`).

Client knowledge must stay inside the client brain. A client brain may cite
a shared/public market or playbook brain via `allowed_shared_scopes`; the
lint rejects anything else as a target.

## Research vs LLM knowledge

Facts carry a `basis`: `source` (documented evidence), `research`
(deterministic analysis), `inference` (operator judgement), or
`model_hypothesis` (LLM-generated). Model hypotheses are always low
confidence and never current. High confidence requires source or research
basis. Current market facts must cite at least one non-model source with
evidence inside the freshness window.

## Commands

```bash
# Validate one brain
python scripts/company_brain_v1.py validate <brain-dir> [--as-of YYYY-MM-DD]

# Lint a root of brains (duplicate scope/dataset IDs, shared-scope targets)
python scripts/company_brain_v1.py lint <root> [--as-of YYYY-MM-DD]

# Deterministic JSON bundle (facts.json, sources.json, manifest.json); no network
python scripts/company_brain_v1.py bundle <brain-dir> --out <new-dir>
```

Add `--json` for machine-readable output. Exit code is non-zero when errors
are found; warnings (e.g., stale current facts) exit zero.

## Conventions

- Start from `templates/company-brain-v1/`.
- Keep real brains in the private client workspace, not in this repo.
- When a fact changes, supersede it: new fact with `supersedes: <old-id>`,
  old fact `status: superseded`.
- Record what you do not know in `knowledge_gaps` instead of inventing facts.
