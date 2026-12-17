import subprocess
from typing import Any

from langchain.tools import tool

from agent_style import console
from config import (
    COMMAND_TIMEOUT_SECONDS,
    CREATIONS_DIR_NAME,
    IGNORED_DIRS,
    MAX_COMMAND_OUTPUT_CHARS,
    MAX_DIRECTORY_ENTRIES,
    MAX_FILE_CHARS,
    MAX_SEARCH_MATCHES,
)
from sandbox import CreationsSandbox


def build_coding_tools(sandbox: CreationsSandbox) -> list[Any]:
    """Create coding tools bound to a single CreationsSandbox instance."""

    @tool
    def start_project(name: str = "") -> str:
        """Create and activate a new project folder inside created_by_agent/ (defaults to next appN)."""
        return sandbox.start_project(name or None)

    @tool
    def select_project(name: str) -> str:
        """Switch the active workspace to an existing project inside created_by_agent/."""
        return sandbox.select_project(name)

    @tool
    def list_projects() -> str:
        """List all projects inside created_by_agent/ and show which one is active."""
        return sandbox.list_projects()

    @tool
    def list_directory(path: str = ".") -> str:
        """List files and subdirectories inside the active project."""
        try:
            target = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if not target.is_dir():
            return f"Error: directory '{path}' not found."

        folders: list[str] = []
        files: list[str] = []
        entries = sorted(target.iterdir(), key=lambda p: p.name.lower())

        for entry in entries:
            if entry.name in IGNORED_DIRS or entry.name.startswith(".env"):
                continue
            if entry.is_dir():
                folders.append(entry.name)
            else:
                files.append(entry.name)
            if len(folders) + len(files) >= MAX_DIRECTORY_ENTRIES:
                break

        sections: list[str] = []
        if folders:
            sections.append("Folders:\n" + "\n".join(folders))
        if files:
            sections.append("Files:\n" + "\n".join(files))
        return "\n\n".join(sections) if sections else "Directory is empty."

    @tool
    def read_file(path: str) -> str:
        """Read a text file inside the active project (capped at 8,000 chars)."""
        try:
            target = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if not target.is_file():
            return f"Error: file '{path}' not found."
        return target.read_text(encoding="utf-8", errors="replace")[:MAX_FILE_CHARS]

    @tool
    def write_file(path: str, content: str) -> str:
        """Create or overwrite a file inside the active project."""
        try:
            target = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if target.is_dir():
            return f"Error: '{path}' is a directory."
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        rel = target.relative_to(sandbox.creations_root)
        return f"Wrote {len(content)} chars to {CREATIONS_DIR_NAME}/{rel}"

    @tool
    def edit_file(path: str, old_text: str, new_text: str) -> str:
        """Replace an exact, unique occurrence of old_text with new_text in an active project file."""
        if not old_text:
            return "Error: old_text cannot be empty."

        try:
            target = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if not target.is_file():
            return f"Error: file '{path}' not found."

        content = target.read_text(encoding="utf-8", errors="replace")
        occurrences = content.count(old_text)
        if occurrences == 0:
            return f"Error: old_text not found in '{path}'."
        if occurrences > 1:
            return (
                f"Error: old_text matched {occurrences} times in '{path}'. "
                "Provide more surrounding context for a unique match."
            )

        updated = content.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        return f"Edited {path} (1 replacement)."

    @tool
    def create_folder(path: str) -> str:
        """Create a folder (and any missing parents) inside the active project."""
        try:
            target = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if target.is_file():
            return "Error: a file already exists at that path."
        target.mkdir(parents=True, exist_ok=True)
        rel = target.relative_to(sandbox.creations_root)
        return f"Folder ready: {CREATIONS_DIR_NAME}/{rel}"

    @tool
    def search_text(query: str, path: str = ".") -> str:
        """Case-insensitive search for text across files in the active project."""
        if not query.strip():
            return "Error: search query cannot be empty."

        try:
            base = sandbox.resolve_safe(path)
        except PermissionError as err:
            return str(err)

        if not base.exists():
            return f"Error: path '{path}' not found."

        assert sandbox.active_project is not None
        needle = query.lower()
        matches: list[str] = []
        candidates = [base] if base.is_file() else sorted(base.rglob("*"))

        for file_path in candidates:
            if not file_path.is_file():
                continue
            resolved = file_path.resolve()
            if not resolved.is_relative_to(sandbox.active_project):
                continue
            rel = resolved.relative_to(sandbox.active_project)
            if any(part in IGNORED_DIRS or part.startswith(".env") for part in rel.parts):
                continue

            text = resolved.read_text(encoding="utf-8", errors="ignore")
            for line_no, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    matches.append(f"{rel}:{line_no}: {line.strip()}")
                    if len(matches) >= MAX_SEARCH_MATCHES:
                        return "\n".join(matches) + "\n... (match limit reached)"

        return "\n".join(matches) if matches else f"No matches found for '{query}'."

    @tool
    def run_command(command: str) -> str:
        """Run a shell command inside the active project after explicit user confirmation."""
        if not command.strip():
            return "Error: command cannot be empty."
        if sandbox.active_project is None:
            return "Error: no active project selected. Call start_project() or select_project(name) first."

        console.print(
            f"\n[bold yellow]⚠ Command requested[/] in [cyan]{CREATIONS_DIR_NAME}/{sandbox.active_project.name}[/]: "
            f"[white]{command}[/]"
        )
        try:
            approval = input("Allow? [y/N]: ").strip().lower()
        except EOFError:
            approval = "n"

        if approval not in {"y", "yes"}:
            return "Command cancelled by user."

        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=sandbox.active_project,
                capture_output=True,
                text=True,
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            combined = (result.stdout or "") + (
                f"\n[stderr]\n{result.stderr}" if result.stderr else ""
            )
            combined = combined.strip()[:MAX_COMMAND_OUTPUT_CHARS] or "(no output)"
            return f"Exit code: {result.returncode}\n{combined}"
        except subprocess.TimeoutExpired:
            return f"Error: command timed out after {COMMAND_TIMEOUT_SECONDS}s."
        except Exception as err:
            return f"Error running command: {err}"

    return [
        start_project,
        select_project,
        list_projects,
        list_directory,
        search_text,
        read_file,
        edit_file,
        write_file,
        create_folder,
        run_command,
    ]
