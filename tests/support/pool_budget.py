"""Resolve how many connections each pytest-xdist worker may pre-warm.

``DBT_CONN_POOL_SIZE`` is a *total* budget for the whole functional test run, not
a per-worker size. Every pytest-xdist worker is a separate process with its own
``ExasolConnectionManager`` pool, so reading the variable as a per-worker size
multiplies the number of pre-warmed database sessions by the worker count: with
``-n8`` and a per-worker size of 32 the suite opens 256 sessions before the first
test runs, which exceeds the Exasol database's session cap (about 248) and makes
new connections fail with ``Connection reset by peer``.

The total budget is split evenly across the workers, with the remainder given to
the lowest worker indices so that the shares add up to the budget exactly.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_POOL_BUDGET = 5
"""Total pre-warm budget used when ``DBT_CONN_POOL_SIZE`` is unset or unusable."""

MAX_POOL_BUDGET = 128
"""Hard ceiling for the total pre-warm budget across all workers.

Leaves room for the sessions the dbt runs open themselves (``threads`` handles
per worker) below the Exasol session cap of about 248.
"""

POOL_BUDGET_VAR = "DBT_CONN_POOL_SIZE"
WORKER_INDEX_VAR = "PYTEST_XDIST_WORKER"
WORKER_COUNT_VAR = "PYTEST_XDIST_WORKER_COUNT"


def parse_budget(raw: str | None, default: int = DEFAULT_POOL_BUDGET) -> int:
    """Parse a raw ``DBT_CONN_POOL_SIZE`` value into a clamped total budget.

    Unusable input falls back to *default* with a diagnostic, a negative value is
    treated as "no pre-warming", and values above :data:`MAX_POOL_BUDGET` are
    clamped so the run stays under the database session cap.
    """
    if raw is None or not raw.strip():
        return default

    try:
        requested = int(raw)
    except ValueError:
        print(f"⚠ {POOL_BUDGET_VAR}={raw!r} is not an integer; using the default of {default}")
        return default

    if requested < 0:
        print(f"⚠ {POOL_BUDGET_VAR}={requested} is negative; connection pre-warming is disabled")
        return 0

    if requested > MAX_POOL_BUDGET:
        print(
            f"⚠ {POOL_BUDGET_VAR}={requested} exceeds the safe ceiling of {MAX_POOL_BUDGET} "
            f"pre-warmed sessions; using {MAX_POOL_BUDGET}"
        )
        return MAX_POOL_BUDGET

    return requested


def parse_worker_index(raw: str | None) -> int:
    """Return the xdist worker index encoded in ``PYTEST_XDIST_WORKER`` (``gw3`` → 3)."""
    if not raw:
        return 0

    digits = "".join(char for char in raw if char.isdigit())
    return int(digits) if digits else 0


def parse_worker_count(raw: str | None) -> int:
    """Return the number of xdist workers, or 1 when the suite runs serially."""
    if not raw:
        return 1

    try:
        return max(1, int(raw))
    except ValueError:
        print(f"⚠ {WORKER_COUNT_VAR}={raw!r} is not an integer; assuming a single worker")
        return 1


def split_budget(total: int, count: int) -> list[int]:
    """Split *total* into *count* integer shares that sum to ``max(0, total)``.

    Workers beyond the budget receive 0 and pre-warm nothing; they still acquire
    connections lazily, so only the pre-warm is skipped.
    """
    workers = max(1, count)
    base, remainder = divmod(max(0, total), workers)
    return [base + (1 if index < remainder else 0) for index in range(workers)]


def worker_budget(total: int, index: int, count: int) -> int:
    """Return the pre-warm budget of worker *index* out of *count* workers."""
    shares = split_budget(total, count)
    return shares[min(max(0, index), len(shares) - 1)]


@dataclass(frozen=True)
class PrewarmPlan:
    """The pre-warm budget of one worker and where it came from."""

    total: int
    worker_index: int
    worker_count: int
    per_worker: int

    def describe(self) -> str:
        """Return a one-line summary of the plan for the test log."""
        return (
            f"Pre-warming {self.per_worker} connection(s) on worker {self.worker_index} of "
            f"{self.worker_count} ({POOL_BUDGET_VAR}={self.total} total across the run)"
        )


def plan_prewarm(env: Mapping[str, str] | None = None) -> PrewarmPlan:
    """Read the pre-warm configuration from *env* (defaults to the process environment)."""
    environment = os.environ if env is None else env
    index_raw = environment.get(WORKER_INDEX_VAR)
    count_raw = environment.get(WORKER_COUNT_VAR)
    if index_raw and not count_raw:
        print(
            f"⚠ {WORKER_INDEX_VAR}={index_raw} is set but {WORKER_COUNT_VAR} is not; "
            f"assuming a single worker, so each worker pre-warms the whole budget"
        )

    total = parse_budget(environment.get(POOL_BUDGET_VAR))
    index = parse_worker_index(index_raw)
    count = parse_worker_count(count_raw)
    return PrewarmPlan(
        total=total,
        worker_index=index,
        worker_count=count,
        per_worker=worker_budget(total, index, count),
    )
