import re
from pathlib import Path

from config import CREATIONS_DIR_NAME

PROJECT_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,49}$")


class CreationsSandbox:
    """Manages `created_by_agent/` and sandboxes all tools to the active `appN` project."""

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root.resolve()
        self.creations_root = (self.workspace_root / CREATIONS_DIR_NAME).resolve()
        self.creations_root.mkdir(parents=True, exist_ok=True)
        self.active_project: Path | None = None

    def _next_app_name(self) -> str:
        existing_nums: list[int] = []
        for entry in self.creations_root.iterdir():
            if entry.is_dir() and entry.name.startswith("app"):
                suffix = entry.name[3:]
                if suffix.isdigit():
                    existing_nums.append(int(suffix))
        next_num = max(existing_nums, default=0) + 1
        return f"app{next_num}"

    @staticmethod
    def _is_protected_parts(parts: tuple[str, ...]) -> bool:
        return any(part == ".git" or part.startswith(".env") for part in parts)

    def start_project(self, name: str | None = None) -> str:
        raw = (name or "").strip()
        if not raw or raw.lower() == "auto":
            project_name = self._next_app_name()
        else:
            if not PROJECT_NAME_RE.match(raw) or raw.startswith(".env"):
                return (
                    "Error: invalid project name. Use letters, numbers, '-' or '_' "
                    "(e.g. 'app1' or 'flask-hello-world')."
                )
            project_name = raw

        target = (self.creations_root / project_name).resolve()
        if not target.is_relative_to(self.creations_root):
            return "Error: invalid project path."
        if target.is_file():
            return f"Error: a file named '{project_name}' already exists."

        target.mkdir(parents=True, exist_ok=True)
        self.active_project = target
        return f"Active project ready: {CREATIONS_DIR_NAME}/{project_name}"

    def select_project(self, name: str) -> str:
        clean = name.strip()
        if not PROJECT_NAME_RE.match(clean):
            return "Error: invalid project name."
        target = (self.creations_root / clean).resolve()
        if not target.is_relative_to(self.creations_root) or not target.is_dir():
            return f"Error: project '{clean}' not found in {CREATIONS_DIR_NAME}/."
        self.active_project = target
        return f"Switched active project to: {CREATIONS_DIR_NAME}/{clean}"

    def list_projects(self) -> str:
        projects = sorted(
            (p.name for p in self.creations_root.iterdir() if p.is_dir()),
            key=str.lower,
        )
        if not projects:
            return f"No projects yet in {CREATIONS_DIR_NAME}/."
        active_name = self.active_project.name if self.active_project else None
        lines = [
            f"- {name} (active)" if name == active_name else f"- {name}"
            for name in projects
        ]
        return f"Projects in {CREATIONS_DIR_NAME}/:\n" + "\n".join(lines)

    def resolve_safe(self, raw_path: str = ".") -> Path:
        if self.active_project is None:
            raise PermissionError(
                "Error: no active project selected. Call start_project() or select_project(name) first."
            )

        raw = Path(raw_path or ".")
        if raw.is_absolute():
            raise PermissionError("Error: absolute paths are not allowed; use relative paths.")

        candidate = (self.active_project / raw).resolve()
        if not candidate.is_relative_to(self.active_project):
            raise PermissionError("Error: path escapes active project.")

        rel_parts = candidate.relative_to(self.active_project).parts
        if self._is_protected_parts(rel_parts):
            raise PermissionError("Error: access to protected path is denied.")
        return candidate
