from pathlib import Path
import sys
import unittest


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import PipelineNode
from services.agent_runner import AgentRunner
from services.pipeline_service import PipelineService


class HomeTransNodePromptTests(unittest.TestCase):
    def prompt(self, node_id: str, skill: str) -> str:
        node = PipelineNode(id=node_id, name=node_id, skill=skill)
        return AgentRunner().build_e2e_prompt(
            [node], "/android", "/target", "/output"
        )

    def test_analysis_contract_is_read_only_and_writes_spec_artifacts(self):
        prompt = self.prompt("analyze", "hmos-spec-generate")
        self.assertIn("HOMETRANS NODE EXECUTION CONTRACT", prompt)
        self.assertIn("Allowed skill: hmos-spec-generate", prompt)
        self.assertIn("/output/.a2c/hometrans/spec", prompt)
        self.assertIn("禁止修改 HarmonyOS 目标工程", prompt)

    def test_ui_codegen_contract_excludes_device_visual_alignment(self):
        prompt = self.prompt("ui-migrate", "hmos-batch-ui-align")
        self.assertIn("资源和 ArkTS UI 生码", prompt)
        self.assertIn("不得执行设备截图", prompt)
        self.assertIn("hmos-resources-convert", prompt)

    def test_logic_codegen_contract_forces_test_skip(self):
        for node_id in ("migrate", "incremental-migrate"):
            with self.subTest(node_id=node_id):
                prompt = self.prompt(node_id, "hmos-convert-pipeline")
                self.assertIn("skip_test=true", prompt)
                self.assertIn("不得调用 self-tester", prompt)
                self.assertIn("/output/.a2c/hometrans", prompt)

    def test_validation_contract_is_terminal_and_build_only(self):
        prompt = self.prompt("validate", "hmos-fix-build-errors")
        self.assertIn("只执行最终编译与错误修复", prompt)
        self.assertIn("不得回到迁移节点", prompt)
        self.assertNotIn("AutoTestAgent", prompt)

    def test_pipeline_wrapper_drops_full_prompt_for_hometrans_analysis(self):
        node = PipelineNode(id="analyze", name="分析", skill="hmos-spec-generate")
        prompt = PipelineService._build_node_scoped_prompt(
            AgentRunner(),
            node,
            "/android",
            "/target",
            "/output",
            "RUN EVERY MIGRATION STAGE",
        )
        self.assertIn("CURRENT NODE EXECUTION BOUNDARY", prompt)
        self.assertIn("不得修改目标工程", prompt)
        self.assertNotIn("RUN EVERY MIGRATION STAGE", prompt)


if __name__ == "__main__":
    unittest.main()
