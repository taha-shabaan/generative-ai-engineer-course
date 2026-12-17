from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel

console = Console()
MAX_PREVIEW_LINES = 4


def _to_text(content: Any) -> str:
    """Normalizes plain strings and Gemini structured content blocks to text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(
            b.get("text", "")
            for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip()
    return str(content).strip()


def _preview(text: str, limit: int = MAX_PREVIEW_LINES) -> str:
    lines = text.splitlines() or ["(empty)"]
    if len(lines) <= limit:
        return "\n".join(lines)
    return "\n".join(lines[:limit]) + f"\n… (+{len(lines) - limit} more lines)"


def stream_updates(
    agent: Any,
    prompt: str,
    *,
    thread_id: str | None = None,
    save_md: str | None = None,
) -> str:
    """Minimal CLI renderer for `stream_mode='updates'` with Rich Markdown + optional .md export."""
    console.print(f"\n[bold white]❯[/] {escape(prompt)}\n")
    inputs = {"messages": [{"role": "user", "content": prompt}]}
    config = {"configurable": {"thread_id": thread_id}} if thread_id else None
    final_md = ""

    with console.status("[#d97757]Thinking...[/]", spinner="dots") as status:
        stream_iter = (
            agent.stream(inputs, config, stream_mode="updates")
            if config is not None
            else agent.stream(inputs, stream_mode="updates")
        )
        for chunk in stream_iter:
            for step, data in chunk.items():
                for msg in data.get("messages", []):
                    tool_calls = getattr(msg, "tool_calls", None)
                    if tool_calls:
                        for call in tool_calls:
                            args = ", ".join(f"{k}={v!r}" for k, v in call["args"].items())
                            console.print(
                                f"[bold #d97757]●[/] [bold]{escape(call['name'])}({escape(args)})[/]"
                            )
                            status.update(f"[#d97757]Running {escape(call['name'])}...[/]")
                        continue

                    text = _to_text(msg.content)
                    if not text:
                        continue

                    if step == "tools":
                        preview = escape(_preview(text)).replace("\n", "\n     ")
                        console.print(f"  [dim]⎿  {preview}[/]\n")
                        status.update("[#d97757]Thinking...[/]")
                    else:
                        final_md = text
                        console.print(
                            Panel(
                                Markdown(text),
                                title="[bold bright_cyan]✦ Agent[/]",
                                title_align="left",
                                border_style="dim cyan",
                            )
                        )

    if save_md and final_md:
        Path(save_md).write_text(final_md + "\n", encoding="utf-8")

    return final_md
