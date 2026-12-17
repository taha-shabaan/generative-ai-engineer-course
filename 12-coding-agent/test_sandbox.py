import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sandbox import CreationsSandbox
from tools import build_coding_tools


class TestCreationsSandboxAndTools(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.sandbox = CreationsSandbox(self.root)
        self.tools = {t.name: t for t in build_coding_tools(self.sandbox)}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # --- Project lifecycle & auto-numbering ---

    def test_creations_root_created_on_init(self) -> None:
        self.assertTrue((self.root / "created_by_agent").is_dir())
        self.assertIn("No projects yet", self.tools["list_projects"].invoke({}))

    def test_tools_blocked_before_project_selected(self) -> None:
        for tool_name, payload in [
            ("list_directory", {"path": "."}),
            ("read_file", {"path": "app.py"}),
            ("write_file", {"path": "app.py", "content": "x"}),
            ("edit_file", {"path": "app.py", "old_text": "a", "new_text": "b"}),
            ("create_folder", {"path": "src"}),
            ("search_text", {"query": "hello"}),
            ("run_command", {"command": "echo hi"}),
        ]:
            result = self.tools[tool_name].invoke(payload)
            self.assertIn("no active project", result.lower(), f"{tool_name}: {result}")

    def test_start_project_auto_increments_and_handles_gaps(self) -> None:
        self.assertIn("created_by_agent/app1", self.tools["start_project"].invoke({}))
        self.assertIn("created_by_agent/app2", self.tools["start_project"].invoke({}))

        # Simulate a manually created app5 -> next should be app6
        (self.root / "created_by_agent" / "app5").mkdir()
        self.assertIn("created_by_agent/app6", self.tools["start_project"].invoke({}))

    def test_invalid_project_names_rejected(self) -> None:
        for bad_name in ["../escape", "a/b", ".env", ".git", "has space", "-dash"]:
            res = self.tools["start_project"].invoke({"name": bad_name})
            self.assertIn("invalid project name", res.lower(), bad_name)

    def test_select_and_list_projects(self) -> None:
        self.tools["start_project"].invoke({})
        self.tools["start_project"].invoke({})
        listed = self.tools["list_projects"].invoke({})
        self.assertIn("- app1", listed)
        self.assertIn("- app2 (active)", listed)

        self.assertIn("not found", self.tools["select_project"].invoke({"name": "app99"}).lower())
        switched = self.tools["select_project"].invoke({"name": "app1"})
        self.assertIn("created_by_agent/app1", switched)
        self.assertIn("- app1 (active)", self.tools["list_projects"].invoke({}))

    # --- Security & isolation edge cases ---

    def test_blocks_path_escape_absolute_paths_and_symlinks(self) -> None:
        self.tools["start_project"].invoke({})
        self.tools["write_file"].invoke({"path": "secret.txt", "content": "app1-only"})
        self.tools["start_project"].invoke({})  # now in app2

        # Cross-project traversal
        self.assertIn("escapes", self.tools["read_file"].invoke({"path": "../app1/secret.txt"}).lower())
        self.assertIn("escapes", self.tools["write_file"].invoke({"path": "../outside.py", "content": "x"}).lower())

        # Absolute path
        self.assertIn("absolute paths", self.tools["read_file"].invoke({"path": "/etc/passwd"}).lower())

        # Symlink pointing outside active project
        outside = self.root / "outside.txt"
        outside.write_text("top-secret", encoding="utf-8")
        link_path = self.root / "created_by_agent" / "app2" / "escape_link.txt"
        os.symlink(outside, link_path)
        self.assertIn("escapes", self.tools["read_file"].invoke({"path": "escape_link.txt"}).lower())

    def test_blocks_protected_env_and_git_paths(self) -> None:
        self.tools["start_project"].invoke({})
        for protected in [".env", ".env.local", "sub/.env", ".git/config"]:
            self.assertIn("denied", self.tools["write_file"].invoke({"path": protected, "content": "x"}).lower())
            self.assertIn("denied", self.tools["read_file"].invoke({"path": protected}).lower())

    # --- File, edit, list, and search edge cases ---

    def test_write_and_folder_type_collisions(self) -> None:
        self.tools["start_project"].invoke({})
        self.tools["create_folder"].invoke({"path": "pkg"})
        self.assertIn("is a directory", self.tools["write_file"].invoke({"path": "pkg", "content": "x"}).lower())

        self.tools["write_file"].invoke({"path": "file.txt", "content": "hi"})
        self.assertIn("file already exists", self.tools["create_folder"].invoke({"path": "file.txt"}).lower())

    def test_edit_file_uniqueness_and_edge_cases(self) -> None:
        self.tools["start_project"].invoke({})
        self.assertIn("cannot be empty", self.tools["edit_file"].invoke({"path": "a.py", "old_text": "", "new_text": "x"}).lower())
        self.assertIn("not found", self.tools["edit_file"].invoke({"path": "missing.py", "old_text": "a", "new_text": "b"}).lower())

        self.tools["write_file"].invoke({"path": "app.py", "content": "x = 1\nx = 1\ny = 2\n"})
        self.assertIn("not found", self.tools["edit_file"].invoke({"path": "app.py", "old_text": "z = 3", "new_text": "z = 4"}).lower())
        self.assertIn("matched 2 times", self.tools["edit_file"].invoke({"path": "app.py", "old_text": "x = 1", "new_text": "x = 9"}).lower())

        ok = self.tools["edit_file"].invoke({"path": "app.py", "old_text": "y = 2", "new_text": "y = 42"})
        self.assertIn("1 replacement", ok)
        self.assertIn("y = 42", self.tools["read_file"].invoke({"path": "app.py"}))

    def test_list_directory_and_search_text_skip_hidden_and_ignored(self) -> None:
        self.tools["start_project"].invoke({})
        app1 = self.root / "created_by_agent" / "app1"
        (app1 / ".env").write_text("SECRET_TOKEN=abc", encoding="utf-8")
        (app1 / "__pycache__").mkdir()
        (app1 / "__pycache__" / "c.py").write_text("SECRET_TOKEN", encoding="utf-8")
        self.tools["write_file"].invoke({"path": "src/main.py", "content": "def greet():\n    return 'Hello'\n"})

        listing = self.tools["list_directory"].invoke({"path": "."})
        self.assertIn("src", listing)
        self.assertNotIn(".env", listing)
        self.assertNotIn("__pycache__", listing)

        self.assertIn("cannot be empty", self.tools["search_text"].invoke({"query": "   "}).lower())
        self.assertIn("no matches", self.tools["search_text"].invoke({"query": "SECRET_TOKEN"}).lower())
        hits = self.tools["search_text"].invoke({"query": "HELLO"})
        self.assertIn("src/main.py:2:", hits)

    # --- Confirmation-gated run_command ---

    def test_run_command_respects_approval_and_cwd(self) -> None:
        self.tools["start_project"].invoke({})
        self.assertIn("cannot be empty", self.tools["run_command"].invoke({"command": "   "}).lower())

        with patch("builtins.input", return_value="n"):
            denied = self.tools["run_command"].invoke({"command": "pwd"})
            self.assertIn("cancelled", denied.lower())

        with patch("builtins.input", return_value="y"):
            allowed = self.tools["run_command"].invoke({"command": "pwd"})
            self.assertIn("Exit code: 0", allowed)
            self.assertIn("created_by_agent/app1", allowed)


if __name__ == "__main__":
    unittest.main()
