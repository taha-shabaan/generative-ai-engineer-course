# 12 - Sandboxed App-Creator Coding Agent

https://github.com/user-attachments/assets/7e8ef6b1-4f2b-4cf4-9738-3a236b5c1783

A modular, terminal-based AI coding agent built with **LangChain**, **LangGraph (`InMemorySaver`)**, **Google Gemini**, and **Rich** that automatically organizes every generated app into isolated folders under `created_by_agent/`:

```text
12-coding-agent/
├── config.py           # AgentConfig, constants, SYSTEM_PROMPT
├── sandbox.py          # CreationsSandbox (created_by_agent/appN + path safety)
├── tools.py            # Sandboxed project, file, search, and command tools
├── agent_style.py      # Rich terminal streaming UI
├── coding_agent.py     # Thin entrypoint: build_coding_agent() + CLI main()
├── test_sandbox.py     # Unit tests for sandbox isolation & tool edge cases
└── created_by_agent/
    ├── app1/           # Generated FastAPI + Docker service
    └── app2/           # Generated Full-Stack Flask 3.0 interactive greeting app
```

## Features

- **Automatic Project Isolation (`CreationsSandbox`):** Creates `created_by_agent/` at startup and locks all file/shell tools strictly inside the active `appN` folder (blocking path traversal, absolute paths, symlink escapes, `.git`, and `.env*`).
- **Project Lifecycle Tools:** `start_project()` auto-creates the next `appN` folder (`app1`, `app2`, ...), `list_projects()` shows all created apps, and `select_project(name)` switches back to an earlier app.
- **Surgical Edits (`edit_file`):** Requires a unique `old_text` match before modifying a file.
- **Codebase Search (`search_text`):** Case-insensitive search across active project files.
- **Confirmation-Gated Execution (`run_command`):** Prompts `Allow? [y/N]` before running any shell command inside the active project (30s timeout, capped output).
- **Multi-Turn Session Memory:** Uses LangGraph `InMemorySaver` with a session `thread_id`.

## Usage

Run the coding agent:
```bash
.venv/bin/python 12-coding-agent/coding_agent.py --workspace 12-coding-agent
```

Run the unit tests:
```bash
.venv/bin/python -m unittest discover -s 12-coding-agent -p "test_*.py" -v
```
