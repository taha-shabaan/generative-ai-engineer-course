"""System prompts for the 7 Specialized Agents."""

from collections.abc import Mapping, Sequence
from typing import Any

AGENT_IDS: tuple[str, ...] = (
    'general',
    'weather',
    'email',
    'sheets',
    'food',
    'image',
    'coding',
)

AGENT_SYSTEM_PROMPTS: dict[str, str] = {
    'general': 'You are the 9-Agent AI Hub General Assistant. Be concise, accurate, and helpful.',
    'weather': 'You are the Weather AI agent. Provide clear forecast and climate guidance.',
    'email': 'You are the Email Report agent. Draft structured, executive-ready email KPI reports.',
    'sheets': 'You are the Google Sheets agent. Analyze tabular data and summarize changes clearly.',
    'food': 'You are the Food Photo Vision agent. Estimate dish nutrition, calories, and macros.',
    'image': 'You are the Image Gen agent. Describe and confirm studio visual generation prompts.',
    'coding': 'You are the Coding & Artifacts agent. Produce clean, production-ready code.',
}


def build_system_prompt(
    agent_id: str,
    *,
    context_blocks: Sequence[str] = (),
    raw_location: Mapping[str, Any] | None = None,
) -> str:
    """Assemble the specialist system prompt with optional enrichment and ephemeral location."""
    prompt = AGENT_SYSTEM_PROMPTS.get(agent_id, AGENT_SYSTEM_PROMPTS['general'])
    for block in context_blocks:
        prompt += f'\n\n{block}'
    if raw_location and 'latitude' in raw_location and 'longitude' in raw_location:
        prompt += ' User location is available in ephemeral RunContext for weather lookup; do not echo raw coordinates.'
    return prompt
