import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

WT_BIN = Path(__file__).resolve().parent.parent / "bin" / "wt"


class MetricsCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "WT_STATE_DIR": self.tmp.name}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_wt(self, *args: str, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(WT_BIN), *args],
            env=self.env,
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_log_and_report_roundtrip(self) -> None:
        dispatch = {
            "repo": "demo",
            "pr_key": "P1",
            "coordinator_provider": "claudeAgent",
            "chosen_provider": "antigravityCli",
            "chosen_model": "gemini-4-neon",
            "effort": "high",
            "routing_reason": "headroom_gap",
            "headroom": {
                "claudeAgent:claude-opus-5-5": {"left": 65, "window": "weekly"},
                "antigravityCli:gemini-4-neon": {"left": 96, "window": "session"},
            },
        }
        res = self.run_wt("metrics", "log", "dispatch", "--json", json.dumps(dispatch))
        self.assertEqual(res.returncode, 0, res.stderr)

        outcome = {
            "repo": "demo",
            "pr_key": "P1",
            "pr_url": "https://github.com/org/demo/pull/1",
            "provider": "antigravityCli",
            "model": "gemini-4-neon",
            "effort": "high",
            "event": "opened",
            "fix_rounds": 1,
            "review_blocking_applied": 1,
            "review_worth_fixing_applied": 2,
            "harness_fallbacks": [],
        }
        res = self.run_wt("metrics", "log", "pr_outcome", input_text=json.dumps(outcome))
        self.assertEqual(res.returncode, 0, res.stderr)

        review = {
            "repo": "demo",
            "target": "wt/feat/x",
            "diff_lines": 180,
            "implementer_family": "gemini",
            "reviewer_count": 3,
            "mixed": True,
            "reviewers": [
                {
                    "lens": "correctness",
                    "provider": "antigravityCli",
                    "model": "fable-5.2",
                    "family": "anthropic",
                    "effort": "high",
                    "proposed": 6,
                    "blocking": 2,
                    "worth_fixing": 3,
                    "rejected": 1,
                    "unique_confirmed": 4,
                    "fallback": None,
                },
                {
                    "lens": "regressions",
                    "provider": "antigravityCli",
                    "model": "gemini-4-neon",
                    "family": "gemini",
                    "effort": "high",
                    "proposed": 6,
                    "blocking": 1,
                    "worth_fixing": 4,
                    "rejected": 1,
                    "unique_confirmed": 1,
                    "fallback": None,
                },
                {
                    "lens": "conventions",
                    "provider": "pi-local",
                    "model": "ollama/qwen3.5:9b",
                    "family": "local",
                    "effort": "medium",
                    "proposed": 2,
                    "blocking": 0,
                    "worth_fixing": 1,
                    "rejected": 1,
                    "unique_confirmed": 1,
                    "fallback": None,
                },
            ],
        }
        res = self.run_wt("metrics", "log", "review", "--json", json.dumps(review))
        self.assertEqual(res.returncode, 0, res.stderr)

        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        self.assertEqual(rep.returncode, 0, rep.stderr)
        data = json.loads(rep.stdout)
        self.assertEqual(data["counts"], {"dispatches": 1, "reviews": 1, "pr_outcomes": 1})
        self.assertEqual(data["routing"][0]["avg_headroom"], 96.0)
        self.assertEqual(data["pr_quality"][0]["avg_fix_rounds"], 1.0)
        self.assertEqual(data["mixed_count3"]["non_implementer_unique"], 4)
        self.assertEqual(data["mixed_count3"]["confirmed"], 11)
        self.assertTrue(any("count=2" in s for s in data["signals"]))

        text_rep = self.run_wt("metrics", "report", "--repo", "demo")
        self.assertEqual(text_rep.returncode, 0, text_rep.stderr)
        self.assertIn("Routing and quota", text_rep.stdout)
        self.assertIn("Review diversity", text_rep.stdout)

    def test_rejects_bad_json(self) -> None:
        res = self.run_wt("metrics", "log", "dispatch", "--json", "{bad")
        self.assertNotEqual(res.returncode, 0)

    def test_tuning_signal_on_rate_limit_and_pi_local_fallback(self) -> None:
        self.run_wt(
            "metrics",
            "log",
            "pr_outcome",
            "--json",
            json.dumps({"repo": "demo", "pr_key": "P2", "provider": "claudeAgent", "event": "rate_limited"}),
        )
        for i in range(5):
            self.run_wt(
                "metrics",
                "log",
                "review",
                "--json",
                json.dumps(
                    {
                        "repo": "demo",
                        "target": f"t{i}",
                        "reviewer_count": 3,
                        "mixed": False,
                        "reviewers": [
                            {
                                "lens": "conventions",
                                "provider": "pi-local",
                                "model": "ollama/qwen3.5:9b",
                                "family": "local",
                                "proposed": 0,
                                "blocking": 0,
                                "worth_fixing": 0,
                                "rejected": 0,
                                "unique_confirmed": 0,
                                "fallback": "pi_local_timeout" if i < 2 else None,
                            }
                        ],
                    }
                ),
            )
        rep = self.run_wt("metrics", "report", "--json")
        data = json.loads(rep.stdout)
        self.assertTrue(any("claudeAgent hit 1 rate_limited" in s for s in data["signals"]))
        self.assertTrue(any("pi-local fallback rate is 40.0%" in s for s in data["signals"]))
        self.assertTrue(any("pi_local_timeout" in s for s in data["signals"]))

    def test_resilient_to_malformed_values_dash_stdin_and_pr_key_folding(self) -> None:
        # '-' stdin arg works and malformed numeric/fallback fields do not crash report.
        res = self.run_wt(
            "metrics",
            "log",
            "review",
            "-",
            input_text=json.dumps(
                {
                    "repo": "demo",
                    "target": "t",
                    "reviewers": [{"lens": "correctness", "proposed": "n/a", "blocking": None}],
                }
            ),
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Pre-PR rate_limited (pr_key only) folds into later opened PR with pr_url.
        self.run_wt(
            "metrics",
            "log",
            "pr_outcome",
            "--json",
            json.dumps(
                {
                    "repo": "demo",
                    "pr_key": "P1",
                    "provider": "claudeAgent",
                    "event": "rate_limited",
                    "harness_fallbacks": "not-a-list",
                }
            ),
        )
        self.run_wt(
            "metrics",
            "log",
            "pr_outcome",
            "--json",
            json.dumps(
                {
                    "repo": "demo",
                    "pr_key": "P1",
                    "pr_url": "https://github.com/org/demo/pull/9",
                    "provider": "claudeAgent",
                    "model": "claude-opus-5-5",
                    "effort": "high",
                    "event": "opened",
                }
            ),
        )
        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        self.assertEqual(rep.returncode, 0, rep.stderr)
        data = json.loads(rep.stdout)
        self.assertEqual(len(data["pr_quality"]), 1)
        self.assertEqual(data["pr_quality"][0]["prs"], 1)
        self.assertEqual(data["pr_quality"][0]["rate_limited"], 1)
        self.assertEqual(data["harness_fallbacks"], {})


if __name__ == "__main__":
    unittest.main()
