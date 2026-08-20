# Company Brain V1 Template

Sanitized, fictitious two-file company brain. Copy this directory as the
starting shape for a new brain (client, market, or playbook), then replace
all values with real, sourced content. Keep real brains in a private
workspace or repo — never commit them here.

- `FACTS.yaml` — scope, identity, lifecycle, optional commercial measurement,
  facts, and knowledge gaps for one scope.
- `SOURCES.yaml` — the evidence each fact cites. Every `source_ids` entry in
  FACTS must resolve to a source here, and `scope_id` must match
  `FACTS.yaml` `scope.id`.

Validate after editing:

```bash
python scripts/company_brain_v1.py validate templates/company-brain-v1
```
