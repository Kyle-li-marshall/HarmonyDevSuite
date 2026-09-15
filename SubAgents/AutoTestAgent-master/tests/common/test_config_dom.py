"""AutoTest.common.config DOM 模型配置加载测试。"""

from AutoTest.common.config import AppConfig, ConfigManager


def test_dom_models_default_empty():
    cfg = AppConfig()
    assert cfg.dom_models == []
    assert cfg.dom_node_min_count == 3


def test_load_dom_model_single_dict(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "dom_model:\n  name: dom-qwen\n  base_url: https://x\n  api_key: k\n  node_min_count: 5\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.dom_models == [{"name": "dom-qwen", "base_url": "https://x", "api_key": "k", "node_min_count": 5}]
    assert cfg.dom_node_min_count == 5


def test_load_dom_model_list_and_default_min_count(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "dom_model:\n  - name: a\n  - name: b\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert len(cfg.dom_models) == 2
    assert cfg.dom_node_min_count == 3


def test_perception_mode_defaults_visual_first_and_keeps_dom_models(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("dom_model:\n  name: dom-qwen\n", encoding="utf-8")
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.perception_mode == "visual-first"
    assert len(cfg.dom_models) == 1


def test_perception_mode_visual_clears_dom_models(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "perception_mode: visual\ndom_model:\n  name: dom-qwen\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.perception_mode == "visual"
    assert cfg.dom_models == []


def test_perception_mode_visual_first_keeps_dom_models(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "perception_mode: visual-first\ndom_model:\n  name: dom-qwen\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.perception_mode == "visual-first"
    assert len(cfg.dom_models) == 1


def test_perception_mode_dom_keeps_dom_models(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "perception_mode: dom\ndom_model:\n  name: dom-qwen\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.perception_mode == "dom"
    assert len(cfg.dom_models) == 1


def test_perception_mode_invalid_defaults_to_visual_first(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "perception_mode: auto\ndom_model:\n  name: dom-qwen\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.perception_mode == "visual-first"
    assert len(cfg.dom_models) == 1
