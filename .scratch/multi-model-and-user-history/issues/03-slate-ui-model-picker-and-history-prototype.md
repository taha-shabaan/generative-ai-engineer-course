# Slate Prototype for Cloud/Local Model Picker & Per-User Thread History

Type: prototype
Status: resolved
Blocked by: 01, 02

## Question

How should the **Cloud/Local grouped Model Picker** (in the top-left Slate header), **per-turn model stamps**, and **chronological Per-User Thread History sidebar** (`Pinned`, `Today`, `Previous 7 Days`, search, rename/delete, agent badges) look and behave inside the finalized Dark (Slate) / Light (Editorial) UI?

Build an interactive in-memory prototype update inside `frontend/src/prototype/` validating:
1. Selecting between multiple Cloud and Local models (including offline local runtime & capability mismatch states).
2. Creating multiple threads per user across different Specialized Agents, switching between them, renaming/pinning/deleting, and seeing per-turn model attribution inside the same thread.
3. Clean visual density across both Dark (Slate) and Light (Editorial) themes.
