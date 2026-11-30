## Agent skills

### Issue tracker

Issues and specs live as GitHub issues in `taha-shabaan/generative-ai-engineer-course` (via `gh`). See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context (`GLOSSARY.md` + `docs/adr/` at the repo root). See `docs/agents/domain.md`.

## Navigation pointers

- **Database, LLM, Vector Store, or Multimodal adapters**: read `docs/adr/` before modifying configuration or adapter seams.
- **Frontend shell, theme, or API contracts**: read `docs/frontend-build-plan.md` alongside the active issue.
- **Verification commands**:
  - Backend: `./.venv/bin/python backend/manage.py check && ./.venv/bin/python backend/manage.py test agents --keepdb`
  - Frontend: `cd frontend && npx tsc --noEmit && npm run lint && npm test && npm run build`
