"""CLI entrypoint for `python -m evals`."""

import sys

from evals.runner import main

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
