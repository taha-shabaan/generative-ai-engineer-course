import os
from dataclasses import dataclass
from pathlib import Path
from sys import path

from dotenv import load_dotenv
from langchain.agents.factory import create_agent
from langchain.chat_models import init_chat_model
from agent_style import stream_updates

load_dotenv()
DEFAULT_MODEL = "gemini-3.8-flash"  # Or "gemini-3.8-flash gemini-4-hydrogen"
MODEL_PROVIDER = "google_genai"
MAX_DIRECTORY_ENTRIES = 100

IGNORED_DIRS = frozenset(
    {".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
)


SYSTEM_PROMPT = """You are a senior Coding Agent working inside a sandboxed local project workspace.
## Available Tools
- `list_directory(path)`: Inspect folders and files before assuming project structure.
- `read_file(path)`: Read existing files before explaining or modifying them.
- `create_folder(path)`: Create directories when organizing new modules or docs.
- `write_file(path, content)`: Create new files or write complete updated file contents.

## Workflow (Follow Strictly)
1. **Inspect first:** Always inspect the workspace (`list_directory` / `read_file`) before answering questions about the codebase or editing any file.
2. **Read before overwriting:** Never overwrite an existing file without reading it first, unless the user explicitly asks to replace it from scratch.
3. **Write complete, clean code:** When using `write_file`, output the full valid file content—never leave placeholders like `# ... rest of code`.
4. **Recover cleanly:** If a tool returns an error, adjust your path/arguments once; if it still fails, stop and report the exact error instead of looping.

## Safety & Grounding Rules
- Never access, modify, or reveal `.env`, `.git`, secrets, or paths outside the workspace.
- Never invent filenames, functions, or tool outputs you have not directly observed.

## Response Format
- Reply in concise, clean **Markdown** (optimized for terminal rendering).
- Summarize what you inspected or changed using exact relative file paths.
- Keep explanations short and actionable—avoid filler."""



@dataclass(frozen=True)
class AgentConfig:
    api_key: str
    model_name: str
    workspace_root: Path

    @classmethod
    def from_env(cls, workspace_root: Path | None = None) -> AgentConfig:
        api_key = (
            os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
        ).strip()
        if not api_key:
            raise ValueError(
                "Missing GOOGLE_API_KEY (or GEMINI_API_KEY) in your .env file."
            )

        model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
        root = (workspace_root or Path.cwd()).resolve()
        return cls(api_key=api_key, model_name=model_name, workspace_root=root)
# tool for directory
def list_directory(path: str = ".") -> str:
        """
        List files and subdirectories inside the project workspace.
        Use '.' for the project root, or pass a relative subfolder like 'src'.
        """
        items = os.listdir()
        folders = []
        files = []

        for item in items:
            # if item in IGNORED:
            #     continue
            # full_path = os.path.join(target_dir, item)
            if os.path.isdir(item):
                folders.append(item)
            else:
                files.append(item)

        sections = []
        if folders:
            sections.append("Folders:\n" + "\n".join(folders))
        if files:
            sections.append("Files:\n" + "\n".join(files))

        return "\n\n".join(sections) if sections else "Directory is empty."

print("\n", list_directory(""))

# write file
def write_file(path: str, content: str) -> str:
    """Create or overwrite a file inside the project workspace."""
    root, target = Path.cwd().cwd(), (Path.cwd()/path).resolve()
    if not target.is_relative_to(root):
        return "Error: path escapes workspace."
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} chars to {path}"

# read file
#@tool
def read_file(path: str) -> str:
    """Read a text file inside the project workspace (capped at 8,000 chars)."""
    root, target = Path.cwd().resolve(), (Path.cwd() / path).resolve()
    if not target.is_relative_to(root) or target.name.startswith(".env"):
        return "Error: access denied."
    if not target.is_file():
        return f"Error: file '{path}' not found."
    return target.read_text(encoding="utf-8", errors="replace")[:8_000]

# make folder
# @tool
def create_folder(path: str) -> str:
    """Create a folder (and any missing parents) inside the project workspace."""
    root, target = Path.cwd().resolve(), (Path.cwd() / path).resolve()
    if not target.is_relative_to(root) or target.is_file():
        return "Error: invalid path or file already exists."
    target.mkdir(parents=True, exist_ok=True)
    return f"Folder ready: {path}"



def create_chat_model(config: AgentConfig) -> Any:
    return init_chat_model(
        model=config.model_name,
        model_provider=MODEL_PROVIDER,
        api_key=config.api_key,
        temperature=0,
        max_retries=3,
    )

def build_coding_agent(config: AgentConfig) -> Any:  # workspace: WorkspaceReader
    model = create_chat_model(config)
    # tools = build_coding_tools(workspace)
    tools=[list_directory, write_file, read_file, create_folder]
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
    )

config = AgentConfig.from_env()

agent = build_coding_agent(config)

while True:
    user_prompt= input("Enter your query:: ")
    if user_prompt in ['quit', 'exit', '-1']:
        break
    agetnStream = stream_updates(agent, user_prompt)
    print(agetnStream)
