"""Ephemeral, immutable Run Context for pure-Python AI engine execution."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

DEFAULT_RECURSION_LIMIT = 15


def _freeze_mapping(value: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not value:
        return MappingProxyType({})
    return MappingProxyType(dict(value))


@dataclass(frozen=True, slots=True)
class RunContext:
    """
    Read-only, ephemeral execution envelope passed from Django TurnRunner into ai_engine.

    Sensitive ephemeral fields (workspace_access_token, raw_location) are excluded from
    repr(), trace metadata, and LangGraph checkpoint configs so they never enter logs or checkpoints.
    """

    run_id: str
    id_correlation: str
    thread_id: str
    agent_id: str
    model_profile: Mapping[str, Any]
    visitor_id: str
    is_authenticated: bool = False
    is_guest_sandbox: bool = True
    toggles: Mapping[str, Any] = field(default_factory=dict)
    attachment_ids: tuple[str, ...] = ()
    workspace_access_token: str | None = field(default=None, repr=False)
    raw_location: Mapping[str, Any] | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, 'model_profile', _freeze_mapping(self.model_profile))
        object.__setattr__(self, 'toggles', _freeze_mapping(self.toggles))
        object.__setattr__(self, 'attachment_ids', tuple(self.attachment_ids))
        if self.raw_location is not None:
            object.__setattr__(self, 'raw_location', _freeze_mapping(self.raw_location))

    def to_trace_metadata(self) -> dict[str, Any]:
        """Return safe LangSmith/structlog trace metadata without secrets or raw GPS."""
        return {
            'run_id': self.run_id,
            'id_correlation': self.id_correlation,
            'thread_id': self.thread_id,
            'agent_id': self.agent_id,
            'model_id': str(self.model_profile.get('id', '')),
            'visitor_id': self.visitor_id,
            'is_authenticated': self.is_authenticated,
            'is_guest_sandbox': self.is_guest_sandbox,
        }

    def to_checkpoint_config(self, *, recursion_limit: int = DEFAULT_RECURSION_LIMIT) -> dict[str, Any]:
        """Return LangGraph runnable config with recursion_limit and safe metadata only."""
        return {
            'configurable': {'thread_id': self.thread_id},
            'recursion_limit': recursion_limit,
            'metadata': self.to_trace_metadata(),
        }
