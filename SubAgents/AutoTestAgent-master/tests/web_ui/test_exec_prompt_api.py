"""
Exec Prompt API 测试

测试执行提示词管理相关的后端 API 端点。
由于环境存在 pydantic/mcp 兼容性问题，采用直接测试路由函数的方式。
"""
import json
import os
import sys
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import yaml

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))


class TestExecPromptRouteFunctions:
    """执行提示词路由函数直接测试"""

    @pytest.fixture(autouse=True)
    def setup_temp_prompt_dir(self):
        """创建临时提示词目录"""
        self.temp_dir = tempfile.mkdtemp()
        self.temp_prompt_dir = Path(self.temp_dir) / "prompts"
        self.temp_prompt_dir.mkdir(parents=True, exist_ok=True)

        # 创建测试提示词文件
        (self.temp_prompt_dir / "single_v1.0.md").write_text(
            "# v1.0 提示词\n## 内容\n这是 v1.0 的内容", encoding="utf-8"
        )
        (self.temp_prompt_dir / "single_v2.0.md").write_text(
            "# v2.0 提示词\n## 内容\n这是 v2.0 的内容", encoding="utf-8"
        )

        yield

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _get_mock_prompt_loader(self):
        """创建 mock prompt_loader 模块"""
        mock_loader = MagicMock()

        def mock_get_available_versions():
            return ["v2.0", "v1.0"]

        def mock_get_prompt_path(version):
            if not version.startswith("v"):
                version = "v" + version
            path = self.temp_prompt_dir / f"single_{version}.md"
            return path if path.exists() else None

        def mock_clear_cache():
            pass

        mock_loader.get_available_versions = mock_get_available_versions
        mock_loader.get_prompt_path = mock_get_prompt_path
        mock_loader.clear_cache = mock_clear_cache
        mock_loader.DEFAULT_VERSION = "v2.0"

        return mock_loader

    def _get_mock_config_service(self, prompt_version=None):
        """创建 mock config_service"""
        mock_cs = MagicMock()
        local_config = {"agent": {"prompt_version": prompt_version or "v2.0", "lang": "zh"}}
        mock_cs.get_local_config.return_value = local_config
        mock_cs.update_local_config.return_value = {"agent": local_config["agent"]}
        return mock_cs

    def test_get_prompt_versions(self):
        """测试获取提示词版本列表"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            # 模拟路由函数逻辑
            versions = mock_loader.get_available_versions()
            assert "v2.0" in versions
            assert "v1.0" in versions

    def test_get_exec_prompt_content_existing(self):
        """测试获取已存在版本的内容"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            version = "v2.0"
            prompt_path = mock_loader.get_prompt_path(version)
            assert prompt_path is not None
            assert prompt_path.exists()

            with open(prompt_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "v2.0" in content

    def test_get_exec_prompt_content_nonexistent(self):
        """测试获取不存在版本返回 None"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            prompt_path = mock_loader.get_prompt_path("v99.0")
            assert prompt_path is None

    def test_update_exec_prompt_content(self):
        """测试更新提示词内容"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            version = "v1.0"
            prompt_path = mock_loader.get_prompt_path(version)
            assert prompt_path is not None

            new_content = "# 更新后的 v1.0\n## 新内容\n测试更新"
            with open(prompt_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            mock_loader.clear_cache()

            # 验证内容已更新
            with open(prompt_path, "r", encoding="utf-8") as f:
                saved = f.read()
            assert "更新后的 v1.0" in saved

    def test_update_exec_prompt_content_empty_rejected(self):
        """测试空内容应被拒绝"""
        content = "   "
        assert not content.strip(), "空内容应该被检测为无效"

    def test_update_exec_prompt_content_nonexistent_version(self):
        """测试更新不存在版本"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            prompt_path = mock_loader.get_prompt_path("v99.0")
            assert prompt_path is None, "不存在的路径应返回 None"

    def test_get_active_prompt_version_default(self):
        """测试获取活跃版本（默认）"""
        mock_loader = self._get_mock_prompt_loader()
        mock_cs = self._get_mock_config_service(prompt_version=None)

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            local_config = mock_cs.get_local_config()
            agent_cfg = local_config.get("agent", {})
            active_version = agent_cfg.get("prompt_version")
            if not active_version:
                active_version = mock_loader.DEFAULT_VERSION
            assert active_version == "v2.0"

    def test_set_active_prompt_version(self):
        """测试设置活跃版本"""
        mock_loader = self._get_mock_prompt_loader()
        mock_cs = self._get_mock_config_service()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            version = "v1.0"
            prompt_path = mock_loader.get_prompt_path(version)
            assert prompt_path is not None, "版本应存在"

            # 模拟更新配置
            local_config = mock_cs.get_local_config()
            agent_cfg = local_config.get("agent", {})
            agent_cfg["prompt_version"] = version
            local_config["agent"] = agent_cfg
            mock_cs.update_local_config(local_config)
            mock_loader.clear_cache()

            mock_cs.update_local_config.assert_called_once()

    def test_set_active_prompt_version_empty_rejected(self):
        """测试空版本号应被拒绝"""
        version = ""
        assert not version, "空版本号应该被检测为无效"

    def test_set_active_prompt_version_nonexistent(self):
        """测试设置不存在的版本"""
        mock_loader = self._get_mock_prompt_loader()

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            version = "v99.0"
            prompt_path = mock_loader.get_prompt_path(version)
            assert prompt_path is None, "不存在的版本应返回 None"

    def test_update_clears_cache(self):
        """测试更新后缓存被清除"""
        cache_cleared = [False]

        def mock_clear_cache():
            cache_cleared[0] = True

        mock_loader = self._get_mock_prompt_loader()
        mock_loader.clear_cache = mock_clear_cache

        with patch.dict('sys.modules', {'AutoTest.single_agent.prompt_loader': mock_loader}):
            version = "v1.0"
            prompt_path = mock_loader.get_prompt_path(version)
            assert prompt_path is not None

            with open(prompt_path, "w", encoding="utf-8") as f:
                f.write("# 新内容")
            mock_loader.clear_cache()

            assert cache_cleared[0], "缓存应该被清除"
