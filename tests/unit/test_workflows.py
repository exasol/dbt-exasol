"""Unit tests for CI matrix resolution and release CI verification workflow scripts."""

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
RELEASE_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "release.yml"
RAW_MATRIX = json.dumps(
    {
        "python_version": ["3.11", "3.12", "3.13", "3.14"],
        "exasol_version": ["8.29.13"],
        "fast_python_version": ["3.14"],
        "fast_exasol_version": ["8.29.13"],
    }
)
SAMPLE_SHA = "2b465b40b9f2665fd269dde25d5a5cd557aab3d3"


def _load_step_script(workflow_path: Path, job_name: str, step_id_or_name: str) -> str:
    workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
    steps = workflow["jobs"][job_name]["steps"]
    for step in steps:
        if step.get("id") == step_id_or_name or step.get("name") == step_id_or_name:
            return str(step["run"])
    raise AssertionError(f"Step {step_id_or_name!r} not found in {workflow_path}")


class TestCiWorkflowMatrix(unittest.TestCase):
    """Test CI path filters and integration matrix resolution script."""

    def test_paths_filter_covers_workflow_lockfile_and_mise(self) -> None:
        """PR integration path filter includes CI config, composite actions, mise.toml, and uv.lock."""
        workflow = yaml.safe_load(CI_WORKFLOW_PATH.read_text(encoding="utf-8"))
        steps = workflow["jobs"]["setup"]["steps"]
        changes_step = next(s for s in steps if s.get("id") == "changes")
        filters = yaml.safe_load(changes_step["with"]["filters"])["integration"]

        for expected in (
            ".github/actions/**",
            ".github/workflows/ci.yml",
            "mise.toml",
            "uv.lock",
        ):
            self.assertIn(expected, filters)

    def _run_integration_step(
        self,
        *,
        event_name: str,
        github_ref: str = "refs/heads/master",
        paths_changed: str = "true",
        requested_python: str = "",
        requested_db: str = "",
    ) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
        script = _load_step_script(CI_WORKFLOW_PATH, "setup", "integration")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mise_bin = tmp_path / "mise"
            mise_bin.write_text(
                f"#!/usr/bin/env bash\nprintf '%s\\n' '{RAW_MATRIX}'\n",
                encoding="utf-8",
            )
            mise_bin.chmod(mise_bin.stat().st_mode | stat.S_IEXEC)
            gh_output = tmp_path / "github_output.txt"
            gh_output.write_text("", encoding="utf-8")

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{tmp_path}:{env.get('PATH', '')}",
                    "GITHUB_OUTPUT": str(gh_output),
                    "GITHUB_REF": github_ref,
                    "EVENT_NAME": event_name,
                    "INTEGRATION_PATHS_CHANGED": paths_changed,
                    "REQUESTED_PYTHON_VERSION": requested_python,
                    "REQUESTED_DB_VERSION": requested_db,
                }
            )
            proc = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", script],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            outputs: dict[str, str] = {}
            for line in gh_output.read_text(encoding="utf-8").splitlines():
                if "=" in line:
                    key, val = line.split("=", 1)
                    outputs[key] = val
            return proc, outputs

    def test_pull_request_uses_fast_matrix_and_respects_path_filter(self) -> None:
        """Pull requests select the single Fast Matrix cell and forward path filter result."""
        for changed in ("true", "false"):
            with self.subTest(changed=changed):
                proc, outputs = self._run_integration_step(
                    event_name="pull_request",
                    paths_changed=changed,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(outputs["run"], changed)
                self.assertEqual(
                    json.loads(outputs["matrix"]),
                    {"python_version": ["3.14"], "exasol_version": ["8.29.13"]},
                )

    def test_push_and_schedule_emit_full_matrix(self) -> None:
        """Main/master pushes and nightly schedules run the Full Matrix."""
        for event_name in ("push", "schedule"):
            with self.subTest(event_name=event_name):
                proc, outputs = self._run_integration_step(
                    event_name=event_name,
                    paths_changed="false",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(outputs["run"], "true")
                self.assertEqual(
                    json.loads(outputs["matrix"]),
                    {
                        "python_version": ["3.11", "3.12", "3.13", "3.14"],
                        "exasol_version": ["8.29.13"],
                    },
                )

    def test_workflow_dispatch_variants_and_invalid_version_rejection(self) -> None:
        """Manual dispatch supports defaults, single Python, 'all', and rejects unknown versions."""
        proc_default, out_default = self._run_integration_step(event_name="workflow_dispatch")
        self.assertEqual(proc_default.returncode, 0, proc_default.stderr)
        self.assertEqual(
            json.loads(out_default["matrix"]),
            {"python_version": ["3.14"], "exasol_version": ["8.29.13"]},
        )

        proc_all, out_all = self._run_integration_step(
            event_name="workflow_dispatch",
            requested_python="all",
        )
        self.assertEqual(proc_all.returncode, 0, proc_all.stderr)
        self.assertEqual(
            json.loads(out_all["matrix"]),
            {
                "python_version": ["3.11", "3.12", "3.13", "3.14"],
                "exasol_version": ["8.29.13"],
            },
        )

        proc_single, out_single = self._run_integration_step(
            event_name="workflow_dispatch",
            requested_python="3.12",
        )
        self.assertEqual(proc_single.returncode, 0, proc_single.stderr)
        self.assertEqual(
            json.loads(out_single["matrix"]),
            {"python_version": ["3.12"], "exasol_version": ["8.29.13"]},
        )

        proc_bad, _ = self._run_integration_step(
            event_name="workflow_dispatch",
            requested_python="3.9",
        )
        self.assertNotEqual(proc_bad.returncode, 0)
        self.assertIn("not uniquely matched", proc_bad.stderr)


class TestReleaseVerifyCiGate(unittest.TestCase):
    """Test release.yml Verify CI Passed gate across completed and in-progress CI runs."""

    def _run_release_gate(
        self,
        runs: list[dict[str, Any]],
        *,
        watch_exit_code: int = 0,
        watched_conclusion: str = "success",
    ) -> tuple[subprocess.CompletedProcess[str], str]:
        script = _load_step_script(RELEASE_WORKFLOW_PATH, "release", "Verify CI Passed")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            runs_file = tmp_path / "runs.json"
            runs_file.write_text(json.dumps(runs), encoding="utf-8")
            calls_log = tmp_path / "gh_calls.log"
            calls_log.write_text("", encoding="utf-8")

            gh_bin = tmp_path / "gh"
            gh_bin.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f'echo "$*" >> "{calls_log}"\n'
                'if [[ "$1 $2" == "run list" ]]; then\n'
                '  jq_expr=""\n'
                "  while [[ $# -gt 0 ]]; do\n"
                '    if [[ "$1" == "--jq" ]]; then jq_expr="$2"; shift 2; else shift; fi\n'
                "  done\n"
                f'  jq -r "$jq_expr" "{runs_file}"\n'
                'elif [[ "$1 $2" == "run watch" ]]; then\n'
                f"  exit {watch_exit_code}\n"
                'elif [[ "$1 $2" == "run view" ]]; then\n'
                f'  jq -r \'.conclusion // ""\' <<< \'{{"conclusion": "{watched_conclusion}"}}\'\n'
                "fi\n",
                encoding="utf-8",
            )
            gh_bin.chmod(gh_bin.stat().st_mode | stat.S_IEXEC)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{tmp_path}:{env.get('PATH', '')}",
                    "HEAD_SHA": SAMPLE_SHA,
                }
            )
            proc = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", script],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            return proc, calls_log.read_text(encoding="utf-8")

    def test_allows_completed_push_or_schedule_success(self) -> None:
        """Completed passing push and schedule runs pass the gate."""
        for event_name in ("push", "schedule"):
            with self.subTest(event_name=event_name):
                proc, calls = self._run_release_gate(
                    [
                        {
                            "databaseId": 101,
                            "event": event_name,
                            "status": "completed",
                            "conclusion": "success",
                        },
                        {
                            "databaseId": 99,
                            "event": "push",
                            "status": "completed",
                            "conclusion": "cancelled",
                        },
                    ]
                )
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertNotIn("run watch", calls)

    def test_dispatch_run_never_qualifies_for_release(self) -> None:
        """A manual dispatch may run a single cell, so it neither passes nor masks the gate."""
        dispatch_success = {
            "databaseId": 402,
            "event": "workflow_dispatch",
            "status": "completed",
            "conclusion": "success",
        }
        push_failure = {
            "databaseId": 401,
            "event": "push",
            "status": "completed",
            "conclusion": "failure",
        }
        for runs, expected in (
            ([dispatch_success, push_failure], "run_id=401"),
            ([dispatch_success], "ci_run=missing"),
        ):
            with self.subTest(expected=expected):
                proc, _ = self._run_release_gate(runs)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(expected, proc.stdout)

    def test_waits_for_in_progress_ci_run_and_succeeds(self) -> None:
        """In-progress push CI run is awaited with gh run watch before allowing release."""
        proc, calls = self._run_release_gate(
            [
                {
                    "databaseId": 202,
                    "event": "push",
                    "status": "in_progress",
                    "conclusion": "",
                }
            ],
            watch_exit_code=0,
            watched_conclusion="success",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("run watch 202 --exit-status", calls)

    def test_blocks_failed_in_progress_or_missing_qualifying_ci_runs(self) -> None:
        """Failed watched runs, failed completed runs, and PR-only runs block the release."""
        proc_watch_fail, _ = self._run_release_gate(
            [{"databaseId": 303, "event": "push", "status": "queued", "conclusion": None}],
            watch_exit_code=1,
            watched_conclusion="failure",
        )
        self.assertNotEqual(proc_watch_fail.returncode, 0)

        proc_failed, _ = self._run_release_gate(
            [{"databaseId": 304, "event": "push", "status": "completed", "conclusion": "failure"}]
        )
        self.assertNotEqual(proc_failed.returncode, 0)

        proc_pr_only, _ = self._run_release_gate(
            [
                {
                    "databaseId": 305,
                    "event": "pull_request",
                    "status": "completed",
                    "conclusion": "success",
                }
            ]
        )
        self.assertNotEqual(proc_pr_only.returncode, 0)
        self.assertIn("ci_run=missing", proc_pr_only.stdout)


if __name__ == "__main__":
    unittest.main()
