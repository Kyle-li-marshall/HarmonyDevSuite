"""
Prompt Loader 单元测试

测试 AutoTest.single_agent.prompt_loader 模块的核心功能。
"""
import os
import sys
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))


class TestParseVersionFromFilename:
    """parse_version_from_filename 函数测试"""

    def test_standard_version(self):
        """测试标准版本号解析"""
        from AutoTest.single_agent.prompt_loader import parse_version_from_filename
        assert parse_version_from_filename("single_v1.0.md") == "v1.0"
        assert parse_version_from_filename("single_v2.0.md") == "v2.0"

    def test_version_without_v_prefix(self):
        """测试不带 v 前缀的版本号"""
        from AutoTest.single_agent.prompt_loader import parse_version_from_filename
        assert parse_version_from_filename("single_1.0.md") == "v1.0"
        assert parse_version_from_filename("single_2.0.md") == "v2.0"

    def test_version_with_suffix(self):
        """测试带后缀的版本号"""
        from AutoTest.single_agent.prompt_loader import parse_version_from_filename
        result = parse_version_from_filename("single_v2.0-beta.md")
        assert result == "v2.0-beta"

    def test_invalid_filename(self):
        """测试无效文件名返回 None"""
        from AutoTest.single_agent.prompt_loader import parse_version_from_filename
        assert parse_version_from_filename("other_v1.0.md") is None
        assert parse_version_from_filename("single.md") is None
        assert parse_version_from_filename("v1.0.md") is None
        assert parse_version_from_filename("") is None


class TestGetAvailableVersions:
    """get_available_versions 函数测试"""

    def test_returns_sorted_versions_descending(self):
        """测试返回按降序排列的版本列表"""
        from AutoTest.single_agent.prompt_loader import get_available_versions
        versions = get_available_versions()
        # 项目中有 v1.0 和 v2.0
        assert "v2.0" in versions
        assert "v1.0" in versions
        # 验证降序
        assert versions.index("v2.0") < versions.index("v1.0")

    def test_empty_directory(self):
        """测试空目录返回空列表"""
        from AutoTest.single_agent import prompt_loader
        with patch.object(prompt_loader, 'PROMPT_DIR', Path("/nonexistent/path")):
            versions = prompt_loader.get_available_versions()
            assert versions == []

    def test_directory_with_no_prompt_files(self):
        """测试目录中没有提示词文件"""
        from AutoTest.single_agent import prompt_loader
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            # 创建一些非提示词文件
            (tmp_path / "readme.txt").write_text("test")
            (tmp_path / "config.yaml").write_text("test")
            with patch.object(prompt_loader, 'PROMPT_DIR', tmp_path):
                versions = prompt_loader.get_available_versions()
                assert versions == []


class TestGetPromptPath:
    """get_prompt_path 函数测试"""

    def test_existing_version(self):
        """测试获取已存在版本的路径"""
        from AutoTest.single_agent.prompt_loader import get_prompt_path
        path = get_prompt_path("v2.0")
        assert path is not None
        assert path.exists()
        assert path.name == "single_v2.0.md"

    def test_version_without_v_prefix(self):
        """测试不带 v 前缀的版本号"""
        from AutoTest.single_agent.prompt_loader import get_prompt_path
        path = get_prompt_path("2.0")
        assert path is not None
        assert path.exists()

    def test_nonexistent_version(self):
        """测试获取不存在版本返回 None"""
        from AutoTest.single_agent.prompt_loader import get_prompt_path
        path = get_prompt_path("v99.0")
        assert path is None

    def test_nonexistent_directory(self):
        """测试目录不存在时返回 None"""
        from AutoTest.single_agent import prompt_loader
        with patch.object(prompt_loader, 'PROMPT_DIR', Path("/nonexistent/path")):
            path = prompt_loader.get_prompt_path("v2.0")
            assert path is None


class TestClearCache:
    """clear_cache 函数测试"""

    def test_clear_cache_removes_all_entries(self):
        """测试清除缓存后缓存为空"""
        from AutoTest.single_agent import prompt_loader
        # 先加载一些内容以填充缓存
        prompt_loader.load_prompt("v2.0")
        assert len(prompt_loader._version_cache) > 0

        # 清除缓存
        prompt_loader.clear_cache()
        assert len(prompt_loader._version_cache) == 0


class TestLoadPrompt:
    """load_prompt 函数测试"""

    def setup_method(self):
        """每个测试前清除缓存"""
        from AutoTest.single_agent import prompt_loader
        prompt_loader.clear_cache()

    def test_load_default_version(self):
        """测试加载默认版本"""
        from AutoTest.single_agent.prompt_loader import load_prompt, DEFAULT_VERSION
        content = load_prompt()
        assert content is not None
        assert len(content) > 0

    def test_load_specific_version(self):
        """测试加载指定版本"""
        from AutoTest.single_agent.prompt_loader import load_prompt
        content = load_prompt("v2.0")
        assert content is not None
        assert len(content) > 0

    def test_load_version_without_v_prefix(self):
        """测试加载不带 v 前缀的版本"""
        from AutoTest.single_agent.prompt_loader import load_prompt
        content = load_prompt("2.0")
        assert content is not None
        assert len(content) > 0

    def test_load_nonexistent_version_raises_error(self):
        """测试加载不存在的版本抛出 FileNotFoundError"""
        from AutoTest.single_agent.prompt_loader import load_prompt
        with pytest.raises(FileNotFoundError) as exc_info:
            load_prompt("v99.0")
        assert "不存在" in str(exc_info.value)

    def test_load_prompt_caches_result(self):
        """测试加载结果被缓存"""
        from AutoTest.single_agent import prompt_loader
        prompt_loader.clear_cache()

        prompt_loader.load_prompt("v2.0")
        assert "v2.0_headers_True" in prompt_loader._version_cache

    def test_load_prompt_returns_cached_value(self):
        """测试缓存命中时直接返回缓存值"""
        from AutoTest.single_agent import prompt_loader
        prompt_loader.clear_cache()

        content1 = prompt_loader.load_prompt("v2.0")
        content2 = prompt_loader.load_prompt("v2.0")
        assert content1 == content2

    def test_load_prompt_with_keep_headers_false(self):
        """测试 keep_headers=False 时加载"""
        from AutoTest.single_agent import prompt_loader
        prompt_loader.clear_cache()

        content = prompt_loader.load_prompt("v2.0", keep_headers=False)
        assert content is not None
        # 缓存键应不同
        assert "v2.0_headers_False" in prompt_loader._version_cache


class TestExtractPromptContent:
    """extract_prompt_content 函数测试"""

    def test_removes_front_matter(self):
        """测试移除 front matter 元数据"""
        from AutoTest.single_agent.prompt_loader import extract_prompt_content
        md = """# Title
> comment
---
## Content
Hello World
"""
        result = extract_prompt_content(md, keep_headers=True)
        assert "## Content" in result
        assert "Hello World" in result
        assert "> comment" not in result

    def test_removes_code_fence_markers(self):
        """测试移除代码块标记"""
        from AutoTest.single_agent.prompt_loader import extract_prompt_content
        md = """## Section
```python
code
```
"""
        result = extract_prompt_content(md, keep_headers=True)
        assert "```python" not in result
        assert "code" in result

    def test_cleans_headers_when_keep_headers_false(self):
        """测试 keep_headers=False 时清理标题标记"""
        from AutoTest.single_agent.prompt_loader import extract_prompt_content
        md = """## Section
### Subsection
Content
"""
        result = extract_prompt_content(md, keep_headers=False)
        assert "Section" in result
        assert "Subsection" in result
        # 标题标记应被移除
        assert "## Section" not in result
        assert "### Subsection" not in result
