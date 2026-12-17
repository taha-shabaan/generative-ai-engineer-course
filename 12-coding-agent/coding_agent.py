import argparse
import uuid
from pathlib import Path
from typing import Any

from langchain.agents.factory import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.memory import InMemorySaver

from agent_style import console, stream_updates
from config import AgentConfig, CREATIONS_DIR_NAME, MODEL_PROVIDER, SYSTEM_PROMPT
from sandbox import CreationsSandbox
from tools import build_coding_tools


def create_chat_model(config: AgentConfig) -> Any:
    return init_chat_model(
        model=config.model_name,
        model_provider=MODEL_PROVIDER,
        api_key=config.api_key,
        temperature=0,
        max_retries=3,
    )


def build_coding_agent(config: AgentConfig, project: str | None = None) -> Any:
    model = create_chat_model(config)
    sandbox = CreationsSandbox(config.workspace_root)
    if project:
        sandbox.start_project(project)
    tools = build_coding_tools(sandbox)
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Sandboxed Local Coding Agent CLI")
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Root directory containing created_by_agent/ (defaults to current directory).",
    )
    parser.add_argument(
        "--project",
        type=str,
        default=None,
        help="Optional project name inside created_by_agent/ to activate on startup (e.g. app1).",
    )
    args = parser.parse_args()

    config = AgentConfig.from_env(workspace_root=args.workspace)
    agent = build_coding_agent(config, project=args.project)
    thread_id = str(uuid.uuid4())

    console.print(
        f"[bold cyan]Coding Agent ready[/] — creations root: "
        f"[white]{config.workspace_root / CREATIONS_DIR_NAME}[/] "
        f"(model: [dim]{config.model_name}[/])"
    )
    console.print("[dim]Type 'exit', 'quit', or '-1' to stop.[/]\n")

    while True:
        try:
            user_prompt = input("Enter your query:: ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not user_prompt:
            continue
        if user_prompt.lower() in {"quit", "exit", "-1"}:
            break

        stream_updates(agent, user_prompt, thread_id=thread_id)


if __name__ == "__main__":
    main()
