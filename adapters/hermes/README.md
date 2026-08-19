# Hermes Adapter

Hermes reads this repo's `skills/` directory directly. Nothing is copied.

## Install

Add this repo's `skills/` path to `skills.external_dirs` in `~/.hermes/config.yaml`:

```yaml
skills:
  external_dirs:
  - ~/.agents/skills
  - ~/Documents/Coding Repositories/agent-seo/skills
```

Paths may be absolute or start with `~`; a relative path resolves against the Hermes
home, not the working directory. Verify Hermes picked them up:

```bash
cd ~/.hermes/hermes-agent && ./venv/bin/python -c \
  "import sys; sys.path.insert(0,'.'); \
   from agent.skill_utils import get_all_skills_dirs; \
   print(*get_all_skills_dirs(), sep='\n')"
```

For Claude Code, symlink each skill into `~/.claude/skills/` rather than copying:

```bash
for d in skills/*/; do ln -s "$PWD/$d" ~/.claude/skills/"$(basename "$d")"; done
```

## Why reference and not copy

- **Git stays authoritative.** A skill is edited here, reviewed here, versioned here.
  Both runtimes read the same bytes, so they cannot drift.
- **The curator cannot reach them.** Hermes archives skills in `~/.hermes/skills/` after
  90 days idle (`stale_after_days`, `archive_after_days` in `config.yaml`). Skills served
  from `external_dirs` are explicitly read-only to the curator. A copied skill is on a
  deletion timer; a referenced one is not.
- **Name collisions resolve safely.** `~/.hermes/skills/` is searched first, then external
  dirs in config order. The bundled-skill sync also indexes external skill names so it will
  not shadow a skill delegated this way.

## Notes

- Skills in this repo are reusable workflow definitions, not client memory.
- Do not commit profile-local credentials or generated report outputs.
- Operational data stays outside the repo, under `.seo-ops/` (gitignored).
