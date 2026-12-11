from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WT_BIN = ROOT / "bin" / "wt"
BUILD_AGENTS = ROOT / "scripts" / "build-agents"
T3_PATCHER = ROOT / "scripts" / "t3code-quota-patch"
T3CODE_MAIN = Path.home() / "sync" / "personal_projects" / "coding" / "t3code" / "main"
T3CODE_TARGET_FILES = (
    "packages/shared/src/usageLimits.ts",
    "apps/server/src/provider/claudeUsageLimits.ts",
    "packages/contracts/src/settings.ts",
    "packages/contracts/src/orchestratorMcp.ts",
    "apps/server/src/mcp/OrchestratorMcpService.ts",
)


def init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "-C", str(repo), "init", "-q", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)


class InstallAndAgentsTest(unittest.TestCase):
    def test_claude_agent_wrappers_match_canonical_prompts(self) -> None:
        res = subprocess.run(
            [sys.executable, str(BUILD_AGENTS), "--target", "claude", "--check"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_antigravity_install_builds_valid_plugin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp) / "wt"
            env = {**os.environ, "AGY_WT_PLUGIN_DIR": str(plugin_dir)}
            res = subprocess.run(
                [str(WT_BIN), "install", "--antigravity", "--source", str(ROOT)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}")
            manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "wt")
            self.assertTrue((plugin_dir / "skills").is_dir())
            self.assertTrue((plugin_dir / "references" / "prompts" / "implementer.md").is_file())
            self.assertTrue((plugin_dir / "references" / "prompts" / "reviewer.md").is_file())
            agents = sorted(p.name for p in (plugin_dir / "agents").glob("*.md"))
            self.assertEqual(
                agents,
                [
                    "herd-reviewer-high.md",
                    "herd-reviewer-medium.md",
                    "herd-reviewer-xhigh.md",
                    "implementer-high.md",
                    "implementer-medium.md",
                    "implementer-xhigh.md",
                ],
            )
            # Ensure no 24KB truncation warning from agy plugin validate
            self.assertNotIn("only the first 24000 are loaded", res.stdout + res.stderr)

    def test_antigravity_install_replaces_links_with_copies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            source = tmp_path / "wt" / "main"
            for rel in (".claude-plugin", "skills", "references", "scripts"):
                shutil.copytree(ROOT / rel, source / rel)
            shared = tmp_path / "shared.md"
            shared.write_text("shared\n", encoding="utf-8")
            (source / "skills" / "pr" / "linked.md").symlink_to(shared)

            plugins = tmp_path / "plugins"
            plugin_dir = plugins / "wt"
            plugin_dir.mkdir(parents=True)
            for name in ("skills", "references"):
                (plugin_dir / name).symlink_to(source / name)

            def snapshot(root: Path) -> dict[str, str]:
                return {
                    str(p.relative_to(root)): p.read_text(encoding="utf-8")
                    for p in root.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts
                }

            def install() -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [str(WT_BIN), "install", "--antigravity", "--source", str(source)],
                    env={**os.environ, "AGY_WT_PLUGIN_DIR": str(plugin_dir)},
                    text=True,
                    capture_output=True,
                    check=False,
                )

            def assert_installed() -> None:
                self.assertEqual([p for p in plugin_dir.rglob("*") if p.is_symlink()], [])
                for name in ("skills", "references"):
                    self.assertFalse((plugin_dir / name).is_symlink())
                    self.assertEqual(snapshot(plugin_dir / name), snapshot(source / name))
                self.assertEqual([p.name for p in plugins.iterdir()], ["wt"])

            before = snapshot(source)
            res = install()
            self.assertEqual(res.returncode, 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}")
            self.assertEqual(snapshot(source), before)
            self.assertEqual((plugin_dir / "skills" / "pr" / "linked.md").read_text(encoding="utf-8"), "shared\n")
            assert_installed()

            # A rerun picks up edits and drops files deleted from the source.
            (source / "skills" / "pr" / "SKILL.md").write_text(
                "---\nname: pr\ndescription: edited\n---\n\nedited\n", encoding="utf-8"
            )
            shutil.rmtree(source / "skills" / "clean")
            (source / "skills" / "pr" / "linked.md").unlink()
            res = install()
            self.assertEqual(res.returncode, 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}")
            self.assertFalse((plugin_dir / "skills" / "clean").exists())
            assert_installed()

            # A copy that fails leaves the installed plugin as it was.
            installed = snapshot(plugin_dir)
            (source / "skills" / "pr" / "dangling.md").symlink_to(tmp_path / "missing.md")
            res = install()
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual(snapshot(plugin_dir), installed)
            self.assertEqual([p.name for p in plugins.iterdir()], ["wt"])

            # The plugin folder itself can be a link left by an older setup.
            (source / "skills" / "pr" / "dangling.md").unlink()
            shutil.rmtree(plugin_dir)
            plugin_dir.symlink_to(source)
            before = snapshot(source)
            res = install()
            self.assertEqual(res.returncode, 0, f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}")
            self.assertFalse(plugin_dir.is_symlink())
            self.assertEqual(snapshot(source), before)
            assert_installed()

    def test_enable_setting_preserves_explicit_false_and_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({"existing": 1}) + "\n", encoding="utf-8")
            os.chmod(settings, 0o600)

            res1 = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--enable-setting", "--settings", str(settings)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res1.returncode, 0, res1.stderr)
            self.assertEqual(stat.S_IMODE(settings.stat().st_mode), 0o600)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data, {"existing": 1, "agentUsageLimitsVisible": True})

            res2 = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--enable-setting", "--settings", str(settings)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("already true", res2.stdout)

            # Explicit false must not be overwritten unless --force-setting is passed.
            settings.write_text(
                json.dumps({"existing": 1, "agentUsageLimitsVisible": False}) + "\n", encoding="utf-8"
            )
            res3 = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--enable-setting", "--settings", str(settings)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res3.returncode, 0, res3.stderr)
            self.assertIn("explicitly false", res3.stdout)
            self.assertFalse(json.loads(settings.read_text(encoding="utf-8"))["agentUsageLimitsVisible"])

            res4 = subprocess.run(
                [
                    sys.executable,
                    str(T3_PATCHER),
                    "--enable-setting",
                    "--force-setting",
                    "--settings",
                    str(settings),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res4.returncode, 0, res4.stderr)
            self.assertTrue(json.loads(settings.read_text(encoding="utf-8"))["agentUsageLimitsVisible"])

    def test_t3code_quota_patch_exit_codes_and_partial_upstream(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_dir = Path(tmp) / "empty"
            empty_dir.mkdir()
            res_missing = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--check", "--repo", str(empty_dir)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_missing.returncode, 2)

            if not all((T3CODE_MAIN / rel).exists() for rel in T3CODE_TARGET_FILES):
                self.skipTest(f"t3code checkout not present at {T3CODE_MAIN}")

            repo = Path(tmp) / "t3"
            for rel in T3CODE_TARGET_FILES:
                dest = repo / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(T3CODE_MAIN / rel, dest)

            res_before = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--check", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_before.returncode, 10, res_before.stderr)

            # --dry-run must leave files untouched.
            res_dry = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--apply", "--dry-run", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
            self.assertIn("Would patch 5 file(s)", res_dry.stdout)
            res_still = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--check", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_still.returncode, 10)

            # Real apply transitions repo to exit 0.
            res_apply = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--apply", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_apply.returncode, 0, res_apply.stderr)
            res_after = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--check", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_after.returncode, 0, res_after.stderr)

            # Revert one file to simulate partial upstream adoption -> exit 11 and refuse apply.
            shutil.copy2(T3CODE_MAIN / T3CODE_TARGET_FILES[0], repo / T3CODE_TARGET_FILES[0])
            res_partial_check = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--check", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_partial_check.returncode, 11)
            res_partial_apply = subprocess.run(
                [sys.executable, str(T3_PATCHER), "--apply", "--repo", str(repo)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_partial_apply.returncode, 11)

    def test_install_t3code_relative_path_and_in_place_guard(self) -> None:
        if not all((T3CODE_MAIN / rel).exists() for rel in T3CODE_TARGET_FILES):
            self.skipTest(f"t3code checkout not present at {T3CODE_MAIN}")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = tmp_path / "t3-standalone"
            for rel in T3CODE_TARGET_FILES:
                dest = repo / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(T3CODE_MAIN / rel, dest)
            init_git_repo(repo)
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)

            settings = tmp_path / "settings.json"
            env = {**os.environ, "T3_SETTINGS_FILE": str(settings)}

            # Relative path without --in-place must refuse to patch non-wt checkout.
            res_refused = subprocess.run(
                [str(WT_BIN), "install", "--t3code", "./t3-standalone", "--apply-t3code", "--source", str(ROOT)],
                cwd=tmp_path,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_refused.returncode, 2)
            self.assertIn("--in-place", res_refused.stderr)

            # Dirty checkout with --in-place must also be refused.
            (repo / "dirty.txt").write_text("dirty\n", encoding="utf-8")
            res_dirty = subprocess.run(
                [
                    str(WT_BIN),
                    "install",
                    "--t3code",
                    "./t3-standalone",
                    "--apply-t3code",
                    "--in-place",
                    "--source",
                    str(ROOT),
                ],
                cwd=tmp_path,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_dirty.returncode, 2)
            self.assertIn("dirty", res_dirty.stderr)
            (repo / "dirty.txt").unlink()

            # Clean checkout with relative path and --in-place succeeds.
            res_ok = subprocess.run(
                [
                    str(WT_BIN),
                    "install",
                    "--t3code",
                    "./t3-standalone",
                    "--apply-t3code",
                    "--in-place",
                    "--source",
                    str(ROOT),
                ],
                cwd=tmp_path,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_ok.returncode, 0, f"stdout:\n{res_ok.stdout}\nstderr:\n{res_ok.stderr}")
            self.assertTrue(json.loads(settings.read_text(encoding="utf-8"))["agentUsageLimitsVisible"])

    def test_dotfiles_cleanup_ordering_cache_guard_and_dirty_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Create a fake remote repo for the wt submodule so git pull --ff-only succeeds offline.
            remote = tmp_path / "wt-remote"
            remote.mkdir()
            init_git_repo(remote)
            (remote / ".claude-plugin").mkdir()
            (remote / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"version": "0.24.0", "description": "test"}) + "\n", encoding="utf-8"
            )
            (remote / "skills" / "herd-review").mkdir(parents=True)
            (remote / "skills" / "herd-review" / "SKILL.md").write_text("herd\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(remote), "add", "."], check=True)
            subprocess.run(["git", "-C", str(remote), "commit", "-q", "-m", "init"], check=True)

            dotfiles = tmp_path / "dotfiles"
            dotfiles.mkdir()
            init_git_repo(dotfiles)
            sub = dotfiles / "claude" / "plugins" / "wt"
            sub.parent.mkdir(parents=True)
            subprocess.run(["git", "clone", "-q", str(remote), str(sub)], check=True)

            # Track legacy duplicates in dotfiles.
            (dotfiles / "claude" / "skills" / "herd-review").mkdir(parents=True)
            (dotfiles / "claude" / "skills" / "herd-review" / "SKILL.md").write_text("old\n", encoding="utf-8")
            (dotfiles / "gemini" / "skills" / "herd-review").mkdir(parents=True)
            (dotfiles / "gemini" / "skills" / "herd-review" / "SKILL.md").write_text("old\n", encoding="utf-8")
            (dotfiles / "gemini" / "agents").mkdir(parents=True)
            (dotfiles / "gemini" / "agents" / "herd-reviewer-high.md").write_text("old\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(dotfiles), "add", "claude/skills", "gemini"], check=True)
            subprocess.run(["git", "-C", str(dotfiles), "commit", "-q", "-m", "legacy"], check=True)

            # Dirty one tracked Gemini agent file to verify it is skipped.
            (dotfiles / "gemini" / "agents" / "herd-reviewer-high.md").write_text("edited\n", encoding="utf-8")

            agy_plugin_dir = tmp_path / "agy-wt"
            claude_cache_dir = tmp_path / "claude-cache"
            claude_cache_dir.mkdir()
            env = {
                **os.environ,
                "DOTFILES_DIR": str(dotfiles),
                "AGY_WT_PLUGIN_DIR": str(agy_plugin_dir),
                "CLAUDE_PLUGIN_CACHE_DIR": str(claude_cache_dir),
            }

            # Run --antigravity --dotfiles with empty Claude cache.
            res1 = subprocess.run(
                [str(WT_BIN), "install", "--antigravity", "--dotfiles", "--source", str(ROOT)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res1.returncode, 0, f"stdout:\n{res1.stdout}\nstderr:\n{res1.stderr}")
            # Gemini plugin built first, so clean gemini legacy skill was pruned via git rm.
            self.assertTrue((agy_plugin_dir / "skills" / "herd-review" / "SKILL.md").is_file())
            self.assertFalse((dotfiles / "gemini" / "skills" / "herd-review").exists())
            # Dirty tracked file was skipped and preserved.
            self.assertTrue((dotfiles / "gemini" / "agents" / "herd-reviewer-high.md").is_file())
            self.assertIn("skipping dirty dotfiles path", res1.stderr)
            # Claude legacy copy was kept because Claude plugin cache had no skills/herd-review.
            self.assertTrue((dotfiles / "claude" / "skills" / "herd-review" / "SKILL.md").is_file())

            # Populate Claude cache, test --dry-run does not remove Claude legacy copy.
            cached_skill = claude_cache_dir / "wt" / "0.24.0" / "skills" / "herd-review" / "SKILL.md"
            cached_skill.parent.mkdir(parents=True)
            cached_skill.write_text("cached\n", encoding="utf-8")

            res_dry = subprocess.run(
                [str(WT_BIN), "install", "--dotfiles", "--dry-run", "--source", str(ROOT)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
            self.assertIn("[dry-run] git -C", res_dry.stdout)
            self.assertTrue((dotfiles / "claude" / "skills" / "herd-review" / "SKILL.md").is_file())

            # Real run now prunes the clean tracked Claude copy via git rm.
            res2 = subprocess.run(
                [str(WT_BIN), "install", "--dotfiles", "--source", str(ROOT)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res2.returncode, 0, f"stdout:\n{res2.stdout}\nstderr:\n{res2.stderr}")
            self.assertFalse((dotfiles / "claude" / "skills" / "herd-review").exists())


if __name__ == "__main__":
    unittest.main()
