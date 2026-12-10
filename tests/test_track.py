from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

WT_BIN = Path(__file__).resolve().parent.parent / "bin" / "wt"
BRANCH = "feat/x"
WTB = f"wt/{BRANCH}"


class TrackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name).resolve()
        self.env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "WT_STATE_DIR": str(tmp / "state"),
        }
        self.container = tmp / "repo"
        self.main = self.container / "main"
        self.wt = self.container / "worktrees" / "wt-feat-x"
        self.main.mkdir(parents=True)
        (self.container / ".wt").write_text("[wt]\n\tname = repo\n")
        self.git(self.main, "init", "-q", "-b", "main")
        self.commit(self.main, "a.txt", "a\n")
        self.base = self.rev("main")
        self.git(self.main, "worktree", "add", "-q", "-b", WTB, str(self.wt), "main")
        self.commit(self.wt, "b.txt", "b\n")
        self.commit(self.wt, "c.txt", "c\n")
        self.tip = self.rev(WTB)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, cwd: Path, *args: str) -> str:
        res = subprocess.run(
            ["git", "-C", str(cwd), *args], env=self.env, text=True, capture_output=True, check=True
        )
        return res.stdout.strip()

    def commit(self, cwd: Path, name: str, text: str) -> None:
        (cwd / name).write_text(text)
        self.git(cwd, "add", name)
        self.git(cwd, "commit", "-q", "-m", name)

    def rev(self, ref: str) -> str:
        return self.git(self.main, "rev-parse", ref)

    def upstream(self) -> str:
        return self.git(self.main, "rev-parse", "--abbrev-ref", f"{BRANCH}@{{upstream}}")

    def track(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(WT_BIN), "track", *args],
            cwd=cwd or self.wt,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def assert_tracked(self, res: subprocess.CompletedProcess[str], at: str) -> None:
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.upstream(), WTB)
        self.assertEqual(self.rev(BRANCH), at)
        self.assertEqual(len(res.stdout.strip().splitlines()), 1, res.stdout)

    def test_missing_branch_is_created(self) -> None:
        res = self.track(BRANCH)
        self.assert_tracked(res, self.tip)
        self.assertIn(f"created {BRANCH} tracking {WTB}", res.stdout)

    def test_no_upstream_is_set(self) -> None:
        self.git(self.main, "branch", BRANCH, WTB)
        res = self.track(BRANCH)
        self.assert_tracked(res, self.tip)
        self.assertIn(f"set upstream to {WTB} (was none)", res.stdout)

    def test_wrong_upstream_is_replaced(self) -> None:
        self.git(self.main, "branch", "--track", BRANCH, "main")
        self.git(self.main, "branch", "-f", BRANCH, WTB)
        res = self.track(WTB)
        self.assert_tracked(res, self.tip)
        self.assertIn(f"set upstream to {WTB} (was main)", res.stdout)

    def test_behind_and_not_checked_out_fast_forwards(self) -> None:
        # The state a coordinated run leaves: a bare <branch> at the start commit, no upstream.
        self.git(self.main, "branch", BRANCH, self.base)
        res = self.track()
        self.assert_tracked(res, self.tip)
        self.assertIn("set upstream", res.stdout)
        self.assertIn("fast-forwarded 2 commits", res.stdout)

    def test_checked_out_and_clean_fast_forwards_in_place(self) -> None:
        self.git(self.main, "switch", "-q", "--track", "-c", BRANCH, "main")
        self.git(self.main, "branch", "--set-upstream-to", WTB, BRANCH)
        res = self.track(BRANCH)
        self.assert_tracked(res, self.tip)
        self.assertIn(f"fast-forwarded 2 commits in {self.main}", res.stdout)
        self.assertTrue((self.main / "c.txt").exists())
        self.assertEqual(self.git(self.main, "status", "--porcelain"), "")

    def test_checked_out_and_dirty_is_left(self) -> None:
        self.git(self.main, "switch", "-q", "-c", BRANCH, "main")
        (self.main / "a.txt").write_text("edited\n")
        res = self.track(BRANCH)
        self.assert_tracked(res, self.base)
        self.assertIn("2 commits behind", res.stdout)
        self.assertIn("uncommitted changes", res.stdout)
        self.assertEqual((self.main / "a.txt").read_text(), "edited\n")

    def test_diverged_fails_and_keeps_local_commits(self) -> None:
        self.git(self.main, "switch", "-q", "-c", BRANCH, "main")
        self.commit(self.main, "local.txt", "local\n")
        self.git(self.main, "switch", "-q", "main")
        local = self.rev(BRANCH)
        res = self.track(BRANCH)
        self.assertEqual(res.returncode, 1)
        self.assertIn("diverged", res.stderr)
        self.assertIn("1 commit of its own, 2 behind", res.stderr)
        self.assertEqual(self.rev(BRANCH), local)
        self.assertEqual(self.upstream(), WTB)

    def test_ahead_is_left_without_failing(self) -> None:
        self.git(self.main, "branch", "--track", BRANCH, WTB)
        self.git(self.main, "switch", "-q", BRANCH)
        self.commit(self.main, "local.txt", "local\n")
        local = self.rev(BRANCH)
        res = self.track(BRANCH)
        self.assert_tracked(res, local)
        self.assertIn("1 commit ahead", res.stdout)

    def test_second_run_is_a_no_op(self) -> None:
        self.assertEqual(self.track(BRANCH).returncode, 0)
        res = self.track(BRANCH)
        self.assert_tracked(res, self.tip)
        self.assertEqual(res.stdout.strip(), f"wt track: {BRANCH}: already tracks {WTB}")

    def test_runs_from_the_container(self) -> None:
        res = self.track(BRANCH, cwd=self.container)
        self.assert_tracked(res, self.tip)

    def test_missing_wt_branch_fails(self) -> None:
        res = self.track("feat/nope")
        self.assertEqual(res.returncode, 1)
        self.assertIn("no local branch wt/feat/nope", res.stderr)

    def test_outside_the_layout_exits_3(self) -> None:
        (self.container / ".wt").unlink()
        res = self.track(BRANCH)
        self.assertEqual(res.returncode, 3)


if __name__ == "__main__":
    unittest.main()
