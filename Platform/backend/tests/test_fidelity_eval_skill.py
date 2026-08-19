"""fidelity-eval Skill 契约测试。

验证 Skill 目录结构、SKILL.md frontmatter、脚本可导入性、
YAML 引用路径一致性，以及旧 services/fidelity/ 已删除。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = REPO_ROOT / ".skills" / "figma-to-arkui" / "fidelity-eval"


class TestFidelityEvalSkillStructure(unittest.TestCase):
    """验证 Skill 目录结构和文件存在性。"""

    def test_skill_md_exists(self):
        self.assertTrue((SKILL_DIR / "SKILL.md").exists(), "SKILL.md must exist")

    def test_script_exists(self):
        script = SKILL_DIR / "scripts" / "run_fidelity_eval.py"
        self.assertTrue(script.exists(), f"Script must exist: {script}")

    def test_services_fidelity_package_exists(self):
        pkg = SKILL_DIR / "services" / "fidelity" / "__init__.py"
        self.assertTrue(pkg.exists(), f"Package init must exist: {pkg}")

    def test_all_18_modules_exist(self):
        expected = [
            "__init__.py", "annotator.py", "comparator.py", "constants.py",
            "extractor.py", "figma_cleaner.py", "graph_matcher.py",
            "harmony_parser.py", "inspector_simplifier.py", "matcher.py",
            "normalizer.py", "report_html.py", "report_md.py", "scorer.py",
            "utils.py", "visual_cleaner.py", "visual_scorer.py",
            "visual_segmenter.py",
        ]
        fidelity_dir = SKILL_DIR / "services" / "fidelity"
        for name in expected:
            self.assertTrue(
                (fidelity_dir / name).exists(),
                f"Module {name} must exist in services/fidelity/",
            )


class TestSkillMdFrontmatter(unittest.TestCase):
    """验证 SKILL.md frontmatter。"""

    def test_frontmatter_has_name_and_description(self):
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: fidelity-eval", content)
        self.assertIn("description:", content)


class TestOldLocationRemoved(unittest.TestCase):
    """验证旧 Platform/backend/services/fidelity/ 已删除。"""

    def test_old_services_fidelity_removed(self):
        old = REPO_ROOT / "Platform" / "backend" / "services" / "fidelity"
        self.assertFalse(old.exists(), f"Old location must be removed: {old}")


class TestScriptImportable(unittest.TestCase):
    """验证脚本可以从 Skill 目录成功执行（import 链路完整）。"""

    def test_script_runs(self):
        import subprocess
        script = SKILL_DIR / "scripts" / "run_fidelity_eval.py"
        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            capture_output=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(result.returncode, 0, f"Script --help failed: {result.stderr}")
        self.assertIn("--mode", result.stdout)
        self.assertIn("--reference-mode", result.stdout)


class TestYamlPathConsistency(unittest.TestCase):
    """验证两个 YAML 场景文件引用的脚本路径指向 Skill 目录。"""

    def _read_yaml(self, rel_path: str) -> str:
        path = REPO_ROOT / "Platform" / "backend" / "config" / "scenarios" / rel_path
        return path.read_text(encoding="utf-8")

    def test_eval_ui_fidelity_yaml(self):
        content = self._read_yaml("evaluation/eval-ui-fidelity.yaml")
        expected = ".skills/figma-to-arkui/fidelity-eval/scripts/run_fidelity_eval.py"
        self.assertIn(expected, content)
        self.assertNotIn(
            "Skills/figma-to-arkui/fidelity-eval/scripts/run_fidelity_eval.py",
            content,
            "Old Skills/ path should not appear in eval-ui-fidelity.yaml",
        )

    def test_d2c_figma_to_arkui_yaml(self):
        content = self._read_yaml("d2c/d2c-figma-to-arkui.yaml")
        expected = ".skills/figma-to-arkui/fidelity-eval/scripts/run_fidelity_eval.py"
        self.assertIn(expected, content)
        self.assertNotIn(
            "Skills/figma-to-arkui/fidelity-eval/scripts/run_fidelity_eval.py",
            content,
            "Old Skills/ path should not appear in d2c-figma-to-arkui.yaml",
        )


if __name__ == "__main__":
    unittest.main()
