"""Unit tests for the connection pre-warm budget shared by pytest-xdist workers.

``DBT_CONN_POOL_SIZE`` is a total budget for the run. These tests pin the split
across workers, the ceiling that keeps the run below the database session cap,
and the diagnostics for unusable input.
"""

import unittest
from contextlib import redirect_stdout
from io import StringIO

from tests.support.pool_budget import (
    DEFAULT_POOL_BUDGET,
    MAX_POOL_BUDGET,
    POOL_BUDGET_VAR,
    WORKER_COUNT_VAR,
    WORKER_INDEX_VAR,
    PrewarmPlan,
    parse_budget,
    parse_worker_count,
    parse_worker_index,
    plan_prewarm,
    split_budget,
    worker_budget,
)


def _capture(func, *args, **kwargs):
    """Call *func*, returning its stdout and its result."""
    buffer = StringIO()
    with redirect_stdout(buffer):
        result = func(*args, **kwargs)
    return buffer.getvalue(), result


class TestParseBudget(unittest.TestCase):
    """Parsing and clamping of the configured total budget."""

    def test_unset_uses_default(self):
        self.assertEqual(parse_budget(None), DEFAULT_POOL_BUDGET)

    def test_blank_uses_default(self):
        self.assertEqual(parse_budget("   "), DEFAULT_POOL_BUDGET)

    def test_configured_value_is_used(self):
        self.assertEqual(parse_budget("32"), 32)

    def test_zero_disables_prewarm(self):
        self.assertEqual(parse_budget("0"), 0)

    def test_negative_value_disables_prewarm_with_diagnostic(self):
        output, budget = _capture(parse_budget, "-4")
        self.assertEqual(budget, 0)
        self.assertIn(POOL_BUDGET_VAR, output)

    def test_value_above_ceiling_is_clamped_with_diagnostic(self):
        output, budget = _capture(parse_budget, "4096")
        self.assertEqual(budget, MAX_POOL_BUDGET)
        self.assertIn(str(MAX_POOL_BUDGET), output)

    def test_non_integer_falls_back_to_default_with_diagnostic(self):
        output, budget = _capture(parse_budget, "lots")
        self.assertEqual(budget, DEFAULT_POOL_BUDGET)
        self.assertIn(POOL_BUDGET_VAR, output)


class TestWorkerDetection(unittest.TestCase):
    """Reading the pytest-xdist worker identity from the environment."""

    def test_missing_worker_counts_as_single_worker(self):
        self.assertEqual(parse_worker_count(None), 1)
        self.assertEqual(parse_worker_index(None), 0)

    def test_worker_index_is_read_from_gw_name(self):
        self.assertEqual(parse_worker_index("gw3"), 3)
        self.assertEqual(parse_worker_index("gw11"), 11)

    def test_worker_index_without_digits_is_zero(self):
        self.assertEqual(parse_worker_index("master"), 0)

    def test_worker_count_is_parsed(self):
        self.assertEqual(parse_worker_count("8"), 8)

    def test_invalid_worker_count_assumes_single_worker(self):
        output, count = _capture(parse_worker_count, "many")
        self.assertEqual(count, 1)
        self.assertIn(WORKER_COUNT_VAR, output)


class TestSplitBudget(unittest.TestCase):
    """Splitting the total budget into per-worker shares."""

    def test_single_worker_receives_the_whole_budget(self):
        self.assertEqual(split_budget(5, 1), [5])

    def test_even_split_sums_to_the_total(self):
        self.assertEqual(split_budget(32, 8), [4] * 8)
        self.assertEqual(sum(split_budget(32, 8)), 32)

    def test_remainder_goes_to_lowest_worker_indices(self):
        self.assertEqual(split_budget(20, 8), [3, 3, 3, 3, 2, 2, 2, 2])
        self.assertEqual(sum(split_budget(20, 8)), 20)

    def test_budget_below_worker_count_leaves_late_workers_unwarmed(self):
        shares = split_budget(5, 8)
        self.assertEqual(shares, [1, 1, 1, 1, 1, 0, 0, 0])
        self.assertEqual(sum(shares), 5)

    def test_zero_budget_warms_nothing(self):
        self.assertEqual(split_budget(0, 8), [0] * 8)

    def test_negative_budget_warms_nothing(self):
        self.assertEqual(split_budget(-3, 2), [0, 0])

    def test_zero_workers_still_produces_one_share(self):
        self.assertEqual(split_budget(4, 0), [4])


class TestWorkerBudget(unittest.TestCase):
    """Selecting one worker's share."""

    def test_index_selects_the_matching_share(self):
        self.assertEqual(worker_budget(20, 0, 8), 3)
        self.assertEqual(worker_budget(20, 4, 8), 2)

    def test_index_out_of_range_clamps_to_last_share(self):
        self.assertEqual(worker_budget(20, 99, 8), 2)

    def test_negative_index_clamps_to_first_share(self):
        self.assertEqual(worker_budget(20, -1, 8), 3)


class TestPlanPrewarm(unittest.TestCase):
    """End-to-end resolution from the process environment."""

    def test_serial_run_uses_the_whole_budget(self):
        plan = plan_prewarm({POOL_BUDGET_VAR: "32"})
        self.assertEqual(plan, PrewarmPlan(total=32, worker_index=0, worker_count=1, per_worker=32))

    def test_unset_budget_uses_the_documented_default(self):
        plan = plan_prewarm({})
        self.assertEqual(plan.total, DEFAULT_POOL_BUDGET)
        self.assertEqual(plan.per_worker, DEFAULT_POOL_BUDGET)

    def test_eight_workers_share_the_documented_budget(self):
        plan = plan_prewarm({POOL_BUDGET_VAR: "32", WORKER_INDEX_VAR: "gw5", WORKER_COUNT_VAR: "8"})
        self.assertEqual(plan.per_worker, 4)
        self.assertEqual((plan.worker_index, plan.worker_count), (5, 8))

    def test_total_prewarmed_sessions_stay_below_the_session_cap(self):
        """-n8 with the highest accepted budget still fits under ~248 sessions."""
        env = {POOL_BUDGET_VAR: str(MAX_POOL_BUDGET), WORKER_COUNT_VAR: "8"}
        total = sum(plan_prewarm({**env, WORKER_INDEX_VAR: f"gw{index}"}).per_worker for index in range(8))
        self.assertEqual(total, MAX_POOL_BUDGET)
        self.assertLess(total, 248)

    def test_each_worker_prewarms_at_most_its_share(self):
        """No worker may pre-warm more than the configured total divided up."""
        env = {POOL_BUDGET_VAR: "20", WORKER_COUNT_VAR: "8"}
        shares = [plan_prewarm({**env, WORKER_INDEX_VAR: f"gw{i}"}).per_worker for i in range(8)]
        self.assertEqual(sum(shares), 20)
        self.assertLessEqual(max(shares), 3)

    def test_describe_reports_share_and_total(self):
        plan = plan_prewarm({POOL_BUDGET_VAR: "24", WORKER_INDEX_VAR: "gw1", WORKER_COUNT_VAR: "8"})
        description = plan.describe()
        self.assertIn("3 connection", description)
        self.assertIn("worker 1 of 8", description)
        self.assertIn("24 total", description)

    def test_worker_index_without_worker_count_warns_about_the_whole_budget(self):
        """A worker that cannot see the worker count must not silently overrun."""
        output, plan = _capture(plan_prewarm, {POOL_BUDGET_VAR: "32", WORKER_INDEX_VAR: "gw3"})
        self.assertEqual(plan.worker_count, 1)
        self.assertEqual(plan.per_worker, 32)
        self.assertIn(WORKER_COUNT_VAR, output)
        self.assertIn(WORKER_INDEX_VAR, output)
