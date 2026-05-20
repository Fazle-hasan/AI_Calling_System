# Contributing

Whether you're a human contributor or an AI agent, this guide gets you productive in under 10 minutes.

## TL;DR

```bash
cp .env.example .env             # add at least GOOGLE_API_KEY for Tier 1 dry-run
cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
cd ../frontend && npm install
# Terminal 1
cd backend && source .venv/bin/activate && uvicorn src.main:app --reload --port 8000
# Terminal 2
cd frontend && npm run dev
# Open http://localhost:3000
```

If anything is unclear, the answer is in [`AGENTS.md`](./AGENTS.md) or [`knowledge_base/`](./knowledge_base/).

## Reading order for a new contributor

1. [`README.md`](./README.md) — what is this project
2. [`AGENTS.md`](./AGENTS.md) — coding conventions, patterns, what NOT to do
3. [`knowledge_base/01-project.md`](./knowledge_base/01-project.md) — requirements & scope
4. [`knowledge_base/05-current-state.md`](./knowledge_base/05-current-state.md) — what's built
5. [`knowledge_base/07-decisions.md`](./knowledge_base/07-decisions.md) — why things are the way they are
6. [`SETUP.md`](./SETUP.md) — bring up locally

For background or "why was X chosen?" type questions, check [`knowledge_base/`](./knowledge_base/) first.

## Workflow

1. **Pick a task.** If it's small, just do it. If it's non-trivial (touches multiple files, changes a provider, etc.), capture intent in a comment on the issue / PR.
2. **Check `AGENTS.md`** for the do's and don'ts.
3. **Check `.cursor/rules/`** for area-specific conventions (auto-applied by Cursor; humans can read them as `*.mdc` markdown).
4. **Make the change.**
5. **Update knowledge base** if you changed anything that touches:
   - dependencies (→ `03-tech-stack.md`)
   - API surface (→ `05-current-state.md`)
   - env vars (→ relevant `providers/*.md`)
   - schema (→ new SQL migration + `providers/supabase.md`)
   - costs (→ `04-costs.md` + `build_cost_excel.py` + regenerate xlsx)
6. **Run health checks** (see below).
7. **Add a CHANGELOG entry** under `## [Unreleased]`.

## Health checks (do these before every PR)

```bash
# 1. Linter (Cursor runs this automatically)

# 2. Python compile + imports
python3 -m compileall -q backend/src
cd backend && source .venv/bin/activate
python -c "from src.main import app; print(f'{len(app.routes)} routes')"

# 3. TypeScript (no emit, just typecheck)
cd frontend && npx tsc --noEmit

# 4. Docker compose validation
docker compose config --quiet

# 5. Knowledge base links + referenced files (run from project root)
python3 -c "
import re
from pathlib import Path
errors = []
for md in Path('knowledge_base').rglob('*.md'):
    for m in re.finditer(r'\[([^\]]+)\]\(([^)]+)\)', md.read_text()):
        target = m.group(2).split('#', 1)[0]
        if target.startswith(('http://', 'https://', '#', 'mailto:')) or not target:
            continue
        if not (md.parent / target).resolve().exists():
            errors.append((md, m.group(2)))
print('OK' if not errors else f'{len(errors)} broken links')
"

# 6. If you changed cost constants — regenerate workbook
python3 knowledge_base/build_cost_excel.py
```

## Style

- **Python:** type hints required on public APIs. Use `loguru.logger`, not `print`. Black-compatible formatting (we don't enforce strictly yet).
- **TypeScript:** strict mode. Avoid `any`. Use `@tanstack/react-query`, not raw `useEffect` for server state.
- **Markdown:** keep paragraphs short, use tables for comparison, code blocks for commands.
- **Commits:** present-tense imperative. "Add X", not "Added X" or "Adds X".

## Don't

- Don't commit secrets. `.env` is git-ignored.
- Don't introduce a new state-management library on the frontend.
- Don't add `pipecat-ai` to `requirements.txt` (use `requirements-voice.txt`).
- Don't swap providers without checking `AGENTS.md` and the `costs-and-providers` Cursor rule.
- Don't bypass `get_settings()` to read env vars directly.

## Need help?

| Question type | Where to look |
|---|---|
| "How does X work?" | `knowledge_base/02-architecture.md` |
| "What does Y cost?" | `knowledge_base/cost_breakdown.xlsx` |
| "Why was Z chosen?" | `knowledge_base/07-decisions.md` |
| "Y is broken" | `knowledge_base/08-troubleshooting.md` |
| "What's wired up already?" | `knowledge_base/05-current-state.md` |

If the answer isn't there, add it once you figure it out.
