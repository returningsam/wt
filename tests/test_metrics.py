from __future__ import annotations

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
            "total_confirmed": 10,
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
                    "unique_confirmed": 4,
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
        self.assertEqual(data["mixed_count3"]["confirmed"], 10)
        self.assertEqual(data["mixed_count3"]["non_implementer_unique_pct"], 40.0)
        self.assertTrue(any("count=2" in s for s in data["signals"]))

        text_rep = self.run_wt("metrics", "report", "--repo", "demo")
        self.assertEqual(text_rep.returncode, 0, text_rep.stderr)
        self.assertIn("Routing and quota", text_rep.stdout)
        self.assertIn("Review diversity", text_rep.stdout)

    def test_rejects_bad_json_and_bad_shapes(self) -> None:
        bad_payloads = [
            ("dispatch", "{bad"),
            ("dispatch", '{"headroom":{"a":{"left":NaN}}}'),
            ("dispatch", '{"headroom":"not-a-dict"}'),
            ("review", '{"reviewers":5}'),
            ("review", '{"reviewers":[{"proposed":"n/a"}]}'),
            ("review", '{"reviewers":[{"blocking":true}]}'),
            ("pr_outcome", '{"harness_fallbacks":"not-a-list"}'),
            ("pr_outcome", '{"fix_rounds":-1}'),
        ]
        for ev_type, payload in bad_payloads:
            res = self.run_wt("metrics", "log", ev_type, "--json", payload)
            self.assertNotEqual(res.returncode, 0, f"expected rejection for {ev_type}: {payload}")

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
        self.assertEqual(data["pi_local"]["runs"], 5)
        self.assertEqual(data["pi_local"]["fallbacks"], 2)
        self.assertEqual(data["pi_local"]["fallback_pct"], 40.0)
        self.assertTrue(any("claudeAgent hit 1 rate_limited" in s for s in data["signals"]))
        self.assertFalse(any("300-line" in s for s in data["signals"]))
        self.assertTrue(any("pi_local_timeout" in s for s in data["signals"]))

    def test_report_resilient_to_malformed_jsonl_lines_and_dash_stdin(self) -> None:
        # '-' stdin arg works for valid JSON.
        res = self.run_wt(
            "metrics",
            "log",
            "review",
            "-",
            input_text=json.dumps(
                {
                    "repo": "demo",
                    "target": "t",
                    "reviewers": [{"lens": "Correctness", "proposed": 2, "blocking": 1, "rejected": 1}],
                }
            ),
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        # Hand-corrupted or legacy malformed lines in metrics.jsonl must not crash report.
        metrics_path = Path(self.tmp.name) / "metrics.jsonl"
        with metrics_path.open("a", encoding="utf-8") as handle:
            handle.write("{corrupt-json\n")
            handle.write(json.dumps({"type": "review", "repo": "demo", "reviewers": 5}) + "\n")
            handle.write(
                json.dumps(
                    {
                        "type": "review",
                        "repo": "demo",
                        "reviewers": [{"lens": "correctness", "proposed": "n/a", "blocking": None}],
                    }
                )
                + "\n"
            )
            handle.write(
                json.dumps(
                    {
                        "type": "pr_outcome",
                        "repo": "demo",
                        "pr_key": "P9",
                        "harness_fallbacks": "not-a-list",
                        "event": "stopped",
                    }
                )
                + "\n"
            )

        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        self.assertEqual(rep.returncode, 0, rep.stderr)
        data = json.loads(rep.stdout)
        self.assertEqual(data["review_diversity"][0]["lens"], "correctness")
        self.assertEqual(data["review_diversity"][0]["runs"], 2)
        self.assertEqual(data["harness_fallbacks"], {})

    def test_pr_outcome_attribution_thread_url_merge_dedup_fallbacks_and_key_reuse(self) -> None:
        events = [
            # First attempt rate-limited on antigravityCli (pr_key + pr_thread_id)
            {
                "repo": "demo",
                "pr_key": "P1",
                "pr_thread_id": "thread-1",
                "provider": "antigravityCli",
                "model": "gemini-4-neon",
                "effort": "high",
                "event": "rate_limited",
            },
            # Resent/opened on claudeAgent with pr_url + pr_key (no pr_thread_id)
            {
                "repo": "demo",
                "pr_key": "P1",
                "pr_url": "https://github.com/org/demo/pull/9",
                "provider": "claudeAgent",
                "model": "claude-opus-5-5",
                "effort": "high",
                "event": "opened",
                "harness_fallbacks": ["self_fallback"],
            },
            # Merged with pr_thread_id + pr_url + same fallback -> must merge and not double-count fallback
            {
                "repo": "demo",
                "pr_key": "P1",
                "pr_thread_id": "thread-1",
                "pr_url": "https://github.com/org/demo/pull/9",
                "provider": "claudeAgent",
                "model": "claude-opus-5-5",
                "effort": "high",
                "event": "merged",
                "harness_fallbacks": ["self_fallback"],
            },
            # New plan reuses pr_key P1 after PR #9 merged -> must be a separate PR
            {
                "repo": "demo",
                "pr_key": "P1",
                "pr_url": "https://github.com/org/demo/pull/10",
                "provider": "claudeAgent",
                "model": "claude-opus-5-5",
                "effort": "high",
                "event": "opened",
            },
            # Placeholder pr_url values must never merge unrelated PRs
            {
                "repo": "demo",
                "pr_url": "none",
                "provider": "claudeAgent",
                "model": "claude-opus-5-5",
                "effort": "medium",
                "event": "stopped",
            },
            {
                "repo": "demo",
                "pr_url": "none",
                "provider": "claudeAgent",
                "model": "claude-opus-5-5",
                "effort": "medium",
                "event": "stopped",
            },
        ]
        for ev in events:
            res = self.run_wt("metrics", "log", "pr_outcome", "--json", json.dumps(ev))
            self.assertEqual(res.returncode, 0, res.stderr)

        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        self.assertEqual(rep.returncode, 0, rep.stderr)
        data = json.loads(rep.stdout)

        by_key = {(r["provider"], r["model"], r["effort"]): r for r in data["pr_quality"]}
        self.assertNotIn(("antigravityCli", "gemini-4-neon", "high"), by_key)
        self.assertEqual(data["rate_limits_by_provider"], {"antigravityCli": 1})
        opus_high = by_key[("claudeAgent", "claude-opus-5-5", "high")]
        self.assertEqual(opus_high["prs"], 2)
        self.assertEqual(opus_high["opened"], 2)
        self.assertEqual(opus_high["merged"], 1)
        self.assertEqual(opus_high["rate_limited"], 1)
        opus_med = by_key[("claudeAgent", "claude-opus-5-5", "medium")]
        self.assertEqual(opus_med["prs"], 2)
        self.assertEqual(opus_med["stopped"], 2)
        self.assertEqual(data["harness_fallbacks"], {"self_fallback": 1})

    def test_min_headroom_missing_chosen_key_returns_none(self) -> None:
        dispatch = {
            "repo": "demo",
            "chosen_provider": "codex",
            "chosen_model": "gpt-5.4",
            "routing_reason": "user_override",
            "headroom": {"claudeAgent:claude-opus-5-5": {"left": 88, "window": "session"}},
        }
        res = self.run_wt("metrics", "log", "dispatch", "--json", json.dumps(dispatch))
        self.assertEqual(res.returncode, 0, res.stderr)

        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        data = json.loads(rep.stdout)
        self.assertIsNone(data["routing"][0]["avg_headroom"])

    def test_nit_precision_and_inferred_shared_finding_dedup(self) -> None:
        review = {
            "repo": "demo",
            "target": "PR#20",
            "implementer_family": "gemini",
            "reviewer_count": 3,
            "mixed": True,
            "reviewers": [
                {
                    "lens": "correctness",
                    "provider": "claudeAgent",
                    "model": "claude-opus-5-5",
                    "family": "anthropic",
                    "proposed": 4,
                    "blocking": 1,
                    "worth_fixing": 2,
                    "rejected": 1,
                    "unique_confirmed": 2,
                },
                {
                    "lens": "regressions",
                    "provider": "antigravityCli",
                    "model": "gemini-4-neon",
                    "family": "gemini",
                    "proposed": 2,
                    "blocking": 0,
                    "worth_fixing": 2,
                    "rejected": 0,
                    "unique_confirmed": 1,
                },
                {
                    "lens": "conventions",
                    "provider": "claudeAgent",
                    "model": "claude-sonnet-5-5",
                    "family": "anthropic",
                    "proposed": 17,
                    "blocking": 0,
                    "worth_fixing": 1,
                    "rejected": 6,
                    "nits": 10,
                    "unique_confirmed": 1,
                },
            ],
        }
        res = self.run_wt("metrics", "log", "review", "--json", json.dumps(review))
        self.assertEqual(res.returncode, 0, res.stderr)

        rep = self.run_wt("metrics", "report", "--repo", "demo", "--json")
        data = json.loads(rep.stdout)
        # Shared finding (1 each on Opus and Gemini) counted once: 2 + 1 + 1 unique + 1 shared = 5 (not 6).
        self.assertEqual(data["mixed_count3"]["confirmed"], 5)
        self.assertEqual(data["mixed_count3"]["non_implementer_unique"], 3)

        sonnet = next(r for r in data["review_diversity"] if r["model"] == "claude-sonnet-5-5")
        self.assertEqual(sonnet["decided"], 7)
        self.assertEqual(sonnet["precision_pct"], 14.3)
        self.assertEqual(data["signals"], [])


if __name__ == "__main__":
    unittest.main()
