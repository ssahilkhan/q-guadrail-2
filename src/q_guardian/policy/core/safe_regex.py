"""Bounded regex matching for policy conditions.

Python's ``re`` backtracks and can run for an unbounded time on a hostile pattern or subject, and a
thread cannot be stopped. The match therefore runs in a separate interpreter process that is killed
when the budget runs out. A kill, a bad pattern or an oversized input raises
``PolicyEvaluationError``, which the evaluator turns into the on-error action (deny).

ponytail: one short-lived process per match (tens of ms). Upgrade path is a linear-time engine
(RE2) in-process; it is not installed and not a dependency here. Ceiling: the child has no memory
limit, only the pattern/subject length caps below.
"""

from __future__ import annotations

import contextvars
import json
import subprocess
import sys
import time

from q_guardian.policy.exceptions import PolicyEvaluationError

MAX_PATTERN_LEN = 256
MAX_SUBJECT_LEN = 4096
REGEX_TIMEOUT_SECONDS = 1.0

# Monotonic deadline of the evaluation in progress; set by the evaluator.
deadline: contextvars.ContextVar[float | None] = contextvars.ContextVar(
    "regex_deadline", default=None
)

_CHILD = (
    "import json,re,sys\np,t=json.load(sys.stdin)\nsys.stdout.write('1' if re.search(p,t) else '0')"
)


def search(pattern: str, text: str) -> bool:
    """``re.search(pattern, text)`` with length caps and a killable time budget."""
    if len(pattern) > MAX_PATTERN_LEN or len(text) > MAX_SUBJECT_LEN:
        raise PolicyEvaluationError("regex pattern or subject exceeds the allowed length")
    budget = REGEX_TIMEOUT_SECONDS
    end = deadline.get()
    if end is not None:
        budget = min(budget, end - time.monotonic())
    if budget <= 0:
        raise PolicyEvaluationError("evaluation time budget exhausted before regex match")
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-c", _CHILD],
            input=json.dumps([pattern, text]),
            capture_output=True,
            text=True,
            timeout=budget,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise PolicyEvaluationError("regex match exceeded its time budget and was killed") from None
    except OSError:
        raise PolicyEvaluationError("regex worker could not be started") from None
    if done.returncode != 0 or done.stdout not in ("0", "1"):
        raise PolicyEvaluationError("regex pattern is invalid")
    return done.stdout == "1"
