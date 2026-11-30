# Coding Standards

Judgement-call standards enforced during `/code-review` (mechanical rules are enforced by `eslint.config.js`, `knip.json`, and `backend/agents/checks.py`).

## Backend (`backend/agents/`)

- **Keep HTTP views thin**: `views.py` handles request parsing, HTTP/SSE framing, and correlation/cookie headers; Turn execution (`turn_runner.py`), quota/identity (`identity.py`), and catalog/capability checks (`model_catalog.py`) live in their own modules.
- **Keep `llm_factory.py` focused**: Instantiate `BaseChatModel` and stream completions; keep `Model Profile` capability matching in `model_catalog.py`.
- **Test at the seam**: Test Turn lifecycle and quota logic directly against `TurnRunner` / `identity` with injected fakes, reserving `test_chat.py` for DRF HTTP/SSE boundary assertions.

## Frontend (`frontend/src/`)

- **Keep `HubShell.tsx` as layout composition**: Domain state machines (`Visitor Identity`, `Model Profile`, `Thread`/`Turn`, workspace panels, media capture) belong in `src/hooks/*`, talking to the backend only through `src/api/*`.
- **Map DTOs at the adapter seam**: `src/api/*` converts backend snake_case DTOs into camelCase domain types (`src/types/domain.ts`).

## Git hygiene

- Scope commits strictly to the active ticket's directories (`backend/agents/`, `frontend/src/`, `docs/`). Never bundle unrelated apps or mass deletions into a feature commit.
