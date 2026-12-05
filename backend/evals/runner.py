"""On-demand LLM quality and latency evaluation runner."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
import json
import time
from typing import Any

from ai_engine.llm import create_chat_model, extract_chunk_text
from ai_engine.prompts import build_system_prompt

DEFAULT_MODEL_PROFILE: dict[str, Any] = {
    'id': 'gemini-2.5-flash',
    'provider': 'Google',
    'tier': 'cloud',
}


@dataclass(frozen=True)
class EvalCase:
    """Single quality/latency evaluation case against an ai_engine agent prompt."""

    name: str
    agent_id: str
    prompt: str
    expected_substrings: tuple[str, ...] = ()
    max_latency_ms: float = 15000.0


@dataclass(frozen=True)
class EvalResult:
    """Structured outcome for a single EvalCase execution."""

    case_name: str
    agent_id: str
    model_id: str
    provider: str
    passed: bool
    latency_ms: float
    output_preview: str
    missing_substrings: tuple[str, ...] = ()
    error: str = ''
    dry_run: bool = False


DEFAULT_EVAL_CASES: tuple[EvalCase, ...] = (
    EvalCase(
        name='general_concise_fact',
        agent_id='general',
        prompt='Reply with the exact word READY and nothing else.',
        expected_substrings=('READY',),
        max_latency_ms=15000.0,
    ),
    EvalCase(
        name='coding_python_function',
        agent_id='coding',
        prompt='Write a Python function named add(a, b) that returns a + b.',
        expected_substrings=('def add',),
        max_latency_ms=15000.0,
    ),
)


def _dry_run_response(case: EvalCase) -> str:
    tokens = ' '.join(case.expected_substrings) if case.expected_substrings else 'OK'
    return f'[dry-run:{case.agent_id}] {tokens}'


def evaluate_case(
    case: EvalCase,
    model_profile: Mapping[str, Any] | None = None,
    *,
    dry_run: bool = False,
    model_factory: Callable[[Mapping[str, Any]], Any] = create_chat_model,
) -> EvalResult:
    """Execute one EvalCase and check expected substrings plus latency SLA."""
    profile = dict(model_profile or DEFAULT_MODEL_PROFILE)
    model_id = str(profile.get('id', 'unknown'))
    provider = str(profile.get('provider', 'unknown'))
    started = time.perf_counter()

    try:
        if dry_run:
            text = _dry_run_response(case)
        else:
            model = model_factory(profile)
            system_prompt = build_system_prompt(case.agent_id)
            response = model.invoke(
                [
                    ('system', system_prompt),
                    ('human', case.prompt),
                ]
            )
            text = extract_chunk_text(response) or str(getattr(response, 'content', '') or '')

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        lowered = text.lower()
        missing = tuple(s for s in case.expected_substrings if s.lower() not in lowered)
        passed = len(missing) == 0 and latency_ms <= case.max_latency_ms
        return EvalResult(
            case_name=case.name,
            agent_id=case.agent_id,
            model_id=model_id,
            provider=provider,
            passed=passed,
            latency_ms=latency_ms,
            output_preview=text[:200],
            missing_substrings=missing,
            dry_run=dry_run,
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return EvalResult(
            case_name=case.name,
            agent_id=case.agent_id,
            model_id=model_id,
            provider=provider,
            passed=False,
            latency_ms=latency_ms,
            output_preview='',
            missing_substrings=case.expected_substrings,
            error=str(exc) or exc.__class__.__name__,
            dry_run=dry_run,
        )


def run_evals(
    *,
    cases: Sequence[EvalCase] = DEFAULT_EVAL_CASES,
    model_profile: Mapping[str, Any] | None = None,
    dry_run: bool = False,
    model_factory: Callable[[Mapping[str, Any]], Any] = create_chat_model,
) -> list[EvalResult]:
    """Run all EvalCases sequentially and return structured EvalResults."""
    return [
        evaluate_case(
            case,
            model_profile=model_profile,
            dry_run=dry_run,
            model_factory=model_factory,
        )
        for case in cases
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Run on-demand LLM quality & latency evals.')
    parser.add_argument('--model', default=DEFAULT_MODEL_PROFILE['id'], help='Model Profile ID')
    parser.add_argument('--provider', default=DEFAULT_MODEL_PROFILE['provider'], help='LLM Provider')
    parser.add_argument('--tier', default=DEFAULT_MODEL_PROFILE['tier'], choices=('cloud', 'local'))
    parser.add_argument('--dry-run', action='store_true', help='Run offline deterministic contract check')
    parser.add_argument('--json', action='store_true', help='Emit machine-readable JSON report')
    args = parser.parse_args(list(argv) if argv is not None else None)

    profile = {'id': args.model, 'provider': args.provider, 'tier': args.tier}
    results = run_evals(model_profile=profile, dry_run=args.dry_run)
    all_passed = all(r.passed for r in results)

    if args.json:
        print(
            json.dumps(
                {
                    'mode': 'dry_run' if args.dry_run else 'live',
                    'model_profile': profile,
                    'all_passed': all_passed,
                    'results': [asdict(r) for r in results],
                }
            )
        )
    else:
        for r in results:
            status = 'PASS' if r.passed else 'FAIL'
            print(f'[{status}] {r.case_name} ({r.agent_id}) {r.latency_ms}ms')
            if r.missing_substrings:
                print(f'  missing: {r.missing_substrings}')
            if r.error:
                print(f'  error: {r.error}')

    return 0 if all_passed else 1
