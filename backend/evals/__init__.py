"""On-demand live LLM evaluation harness (isolated from Django and offline CI)."""

from evals.runner import DEFAULT_EVAL_CASES, EvalCase, EvalResult, evaluate_case, main, run_evals

__all__ = [
    'DEFAULT_EVAL_CASES',
    'EvalCase',
    'EvalResult',
    'evaluate_case',
    'main',
    'run_evals',
]
