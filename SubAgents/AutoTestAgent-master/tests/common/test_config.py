"""AutoTest.common.config 配置加载与数据类测试。"""

from pathlib import Path

from AutoTest.common.config import AppConfig, ConfigManager, ContextCompressionConfig, ModelConfig


class TestAppConfigDefaults:
    def test_default_values(self):
        c = AppConfig()
        assert c.execute_provider == ""
        assert c.execute_mode == "mcp"
        assert c.max_steps == 100
        assert c.lang == "zh"
        assert c.task_timeout == 1800
        assert c.decision_models == []
        assert c.skill_max_steps == 0
        assert isinstance(c.context_compression, ContextCompressionConfig)
        assert c.context_compression.enabled is True


class TestModelConfig:
    def test_defaults(self):
        m = ModelConfig()
        assert m.provider == "glm"
        assert m.max_tokens == 2048
        assert m.temperature == 0.1


class TestConfigManagerLoadFile:
    def test_load_yaml_config(self, tmp_path: Path):
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(
            """
execute_model:
  name: test-model
  base_url: http://localhost
  api_key: sk-test
  provider: glm
decision_model:
  - name: decision-model
    base_url: http://localhost
    api_key: sk-decision
agent:
  max_steps: 50
  lang: en
""",
            encoding="utf-8",
        )
        cm = ConfigManager()
        cm.load_file_config(str(yaml_file))
        cfg = cm.get_effective_config()
        assert cfg.execute_model_name == "test-model"
        assert cfg.execute_provider == "glm"
        assert len(cfg.decision_models) == 1
        assert cfg.max_steps == 50
        assert cfg.lang == "en"

    def test_load_skill_max_steps(self, tmp_path: Path):
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(
            """
execute_model:
  name: test-model
  base_url: http://localhost
  api_key: sk-test
  provider: glm
skill_max_steps: 15
""",
            encoding="utf-8",
        )
        cm = ConfigManager()
        cm.load_file_config(str(yaml_file))
        assert cm.get_effective_config().skill_max_steps == 15

    def test_skill_max_steps_default_zero(self, tmp_path: Path):
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(
            """
execute_model:
  name: test-model
  base_url: http://localhost
  api_key: sk-test
""",
            encoding="utf-8",
        )
        cm = ConfigManager()
        cm.load_file_config(str(yaml_file))
        assert cm.get_effective_config().skill_max_steps == 0

    def test_load_llm_stream_timeout(self, tmp_path: Path):
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(
            """
execute_model:
  name: test-model
  base_url: http://localhost
  api_key: sk-test
agent:
  llm_stream_timeout: 600
""",
            encoding="utf-8",
        )
        cm = ConfigManager()
        cm.load_file_config(str(yaml_file))
        assert cm.get_effective_config().llm_stream_timeout == 600

    def test_llm_stream_timeout_default_300(self, tmp_path: Path):
        yaml_file = tmp_path / "config.yaml"
        yaml_file.write_text(
            """
execute_model:
  name: test-model
  base_url: http://localhost
  api_key: sk-test
agent:
  task_timeout: 900
""",
            encoding="utf-8",
        )
        cm = ConfigManager()
        cm.load_file_config(str(yaml_file))
        cfg = cm.get_effective_config()
        assert cfg.task_timeout == 900
        assert cfg.llm_stream_timeout == 300

    def test_missing_file_no_crash(self):
        cm = ConfigManager()
        cm.load_file_config("nonexistent.yaml")
        cfg = cm.get_effective_config()
        assert cfg.execute_provider == ""
