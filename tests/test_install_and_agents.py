import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WT_BIN = ROOT / "bin" / "wt"
BUILD_AGENTS = ROOT / "scripts" / "build-agents"
T3_PATCHER = ROOT / "scripts" / "t3code-quota-patch"


class InstallAndAgentsTest(unittest.TestCase):
    def test_claude_agent_wrappers_match_canonical_prompts(self) -> None:
        res = subprocess.run(
            ["python3", str(BUILD_AGENTS), "--target", "claude", "--check"],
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

    def test_enable_setting_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({"existing": 1}) + "\n", encoding="utf-8")
            res1 = subprocess.run(
                ["python3", str(T3_PATCHER), "--enable-setting", "--settings", str(settings)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res1.returncode, 0, res1.stderr)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data, {"existing": 1, "agentUsageLimitsVisible": True})

            res2 = subprocess.run(
                ["python3", str(T3_PATCHER), "--enable-setting", "--settings", str(settings)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res2.returncode, 0, res2.stderr)
            self.assertIn("already true", res2.stdout)


if __name__ == "__main__":
    unittest.main()
