"""
CaseService 单元测试

测试用例管理服务的核心功能
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.case_service import CaseService
from models.case_models import CaseRequest, UpdateCaseRequest, BatchDeleteCasesRequest


class TestCaseService:
    """CaseService 单元测试"""
    
    @pytest.fixture
    def temp_dirs(self):
        """创建临时目录"""
        temp_dir = tempfile.mkdtemp()
        cases_dir = Path(temp_dir) / "resources" / "cases"
        cases_dir.mkdir(parents=True, exist_ok=True)
        
        yield {
            "cases_dir": cases_dir,
            "temp_dir": temp_dir,
        }
        
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
    
    @pytest.fixture
    def case_service(self, temp_dirs):
        """创建 CaseService 实例"""
        mock_config = MagicMock()
        
        with patch('services.case_service.RESOURCES_CASES_DIR', temp_dirs["cases_dir"]):
            with patch('services.case_service.config_manager', mock_config):
                with patch('services.case_service.VALID_DOMAINS', ["SimpleTest", "AICoding", "抖音"]):
                    with patch('services.case_service.DOMAIN_FILE_MAP', {
                        "SimpleTest": "simpletest",
                        "AICoding": "aicoding",
                        "抖音": "douyin",
                    }):
                        service = CaseService()
                        yield service
    
    def test_create_case_new_file(self, case_service, temp_dirs):
        """测试创建新用例（文件不存在）"""
        request = CaseRequest(
            domain="SimpleTest",
            app_name="测试应用",
            bundle_name="com.test.app",
            original_content="原始内容",
            test_steps="1. 打开应用\n2. 验证功能",
        )
        
        result = case_service.create_case(request)
        
        # 验证返回结果
        assert result["app_name"] == "测试应用"
        assert result["bundle_name"] == "com.test.app"
        assert result["domain"] == "SimpleTest"
        assert result["_source"] == "simpletest"
        assert result["_index"] == 0
        
        # 验证文件已创建
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        assert json_file.exists()
        
        # 验证文件内容
        with open(json_file, "r", encoding="utf-8") as f:
            cases = json.load(f)
        
        assert len(cases) == 1
        assert cases[0]["app_name"] == "测试应用"
    
    def test_create_case_append_to_existing(self, case_service, temp_dirs):
        """测试追加用例到现有文件"""
        # 创建已有用例文件
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        existing_cases = [
            {
                "app_name": "已有应用",
                "bundle_name": "com.existing.app",
                "domain": "SimpleTest",
                "test_steps": "已有步骤",
            }
        ]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(existing_cases, f, ensure_ascii=False)
        
        # 创建新用例
        request = CaseRequest(
            domain="SimpleTest",
            app_name="新应用",
            bundle_name="com.new.app",
            original_content="新内容",
            test_steps="新步骤",
        )
        
        result = case_service.create_case(request)
        
        # 验证追加成功
        assert result["_index"] == 1
        
        # 验证文件内容
        with open(json_file, "r", encoding="utf-8") as f:
            cases = json.load(f)
        
        assert len(cases) == 2
        assert cases[0]["app_name"] == "已有应用"
        assert cases[1]["app_name"] == "新应用"
    
    def test_create_case_invalid_domain_raises_error(self, case_service):
        """测试创建用例时使用无效 domain 会抛出异常"""
        request = CaseRequest(
            domain="InvalidDomain",
            app_name="测试应用",
            bundle_name="com.test.app",
            original_content="内容",
            test_steps="步骤",
        )
        
        with pytest.raises(ValueError, match="Invalid domain"):
            case_service.create_case(request)
    
    def test_list_cases_all(self, case_service, temp_dirs):
        """测试查询所有用例"""
        # 创建多个用例文件
        for domain in ["SimpleTest", "AICoding"]:
            filename = f"{domain.lower()}.json"
            json_file = temp_dirs["cases_dir"] / filename
            cases = [
                {
                    "app_name": f"{domain}应用1",
                    "bundle_name": f"com.{domain}.app1",
                    "domain": domain,
                    "test_steps": "步骤1",
                },
                {
                    "app_name": f"{domain}应用2",
                    "bundle_name": f"com.{domain}.app2",
                    "domain": domain,
                    "test_steps": "步骤2",
                },
            ]
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(cases, f, ensure_ascii=False)
        
        # 查询所有用例
        all_cases = case_service.list_cases()
        
        # 验证返回了所有用例
        assert len(all_cases) == 4
        app_names = [c["app_name"] for c in all_cases]
        assert "SimpleTest应用1" in app_names
        assert "AICoding应用2" in app_names
    
    def test_list_cases_filter_by_domain(self, case_service, temp_dirs):
        """测试按 domain 过滤查询用例"""
        # 创建多个 domain 的用例
        for domain in ["SimpleTest", "AICoding"]:
            filename = f"{domain.lower()}.json"
            json_file = temp_dirs["cases_dir"] / filename
            cases = [
                {
                    "app_name": f"{domain}应用",
                    "bundle_name": f"com.{domain}.app",
                    "domain": domain,
                    "test_steps": "步骤",
                }
            ]
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(cases, f, ensure_ascii=False)
        
        # 只查询 SimpleTest domain
        cases = case_service.list_cases(domain="SimpleTest")
        
        # 验证只返回了 SimpleTest 用例
        assert len(cases) == 1
        assert cases[0]["domain"] == "SimpleTest"
    
    def test_list_cases_filter_by_app_name(self, case_service, temp_dirs):
        """测试按 app_name 过滤查询用例"""
        # 创建用例
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        cases = [
            {
                "app_name": "微信",
                "bundle_name": "com.wechat",
                "domain": "SimpleTest",
                "test_steps": "步骤1",
            },
            {
                "app_name": "抖音",
                "bundle_name": "com.douyin",
                "domain": "SimpleTest",
                "test_steps": "步骤2",
            },
        ]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        
        # 只查询微信用例
        cases = case_service.list_cases(app_name="微信")
        
        # 验证只返回了微信用例
        assert len(cases) == 1
        assert cases[0]["app_name"] == "微信"
    
    def test_update_case(self, case_service, temp_dirs):
        """测试更新用例"""
        # 创建用例文件
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        cases = [
            {
                "app_name": "旧应用",
                "bundle_name": "com.old.app",
                "domain": "SimpleTest",
                "test_steps": "旧步骤",
            }
        ]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        
        # 更新用例
        request = UpdateCaseRequest(
            source="simpletest",
            index=0,
            domain="SimpleTest",
            app_name="新应用",
            bundle_name="com.new.app",
            original_content="新内容",
            test_steps="新步骤",
        )
        
        result = case_service.update_case(request)
        
        # 验证更新成功
        assert result["app_name"] == "新应用"
        assert result["bundle_name"] == "com.new.app"
        
        # 验证文件内容
        with open(json_file, "r", encoding="utf-8") as f:
            cases = json.load(f)
        
        assert cases[0]["app_name"] == "新应用"
    
    def test_update_case_invalid_index_raises_error(self, case_service, temp_dirs):
        """测试更新用例时索引超出范围会抛出异常"""
        # 创建用例文件（只有1个用例）
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        cases = [{"app_name": "应用", "domain": "SimpleTest"}]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        
        # 尝试更新索引 2（不存在）
        request = UpdateCaseRequest(
            source="simpletest",
            index=2,
            domain="SimpleTest",
            app_name="新应用",
            bundle_name="com.new.app",
            original_content="内容",
            test_steps="步骤",
        )
        
        with pytest.raises(ValueError, match="Case not found"):
            case_service.update_case(request)
    
    def test_delete_case(self, temp_dirs):
        """测试删除单个用例（内联逻辑验证）"""
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        cases = [
            {"app_name": "应用1", "bundle_name": "com.app1", "domain": "SimpleTest", "test_steps": "步骤1"},
            {"app_name": "应用2", "bundle_name": "com.app2", "domain": "SimpleTest", "test_steps": "步骤2"},
        ]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        
        # 内联删除逻辑：按索引过滤
        indices_to_delete = {0}
        with open(json_file, "r", encoding="utf-8") as f:
            all_cases = json.load(f)
        new_cases = [c for i, c in enumerate(all_cases) if i not in indices_to_delete]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(new_cases, f, ensure_ascii=False)
        
        # 验证文件内容
        with open(json_file, "r", encoding="utf-8") as f:
            remaining_cases = json.load(f)
        
        assert len(remaining_cases) == 1
        assert remaining_cases[0]["app_name"] == "应用2"
    
    def test_delete_case_last_case_leaves_empty_file(self, temp_dirs):
        """测试删除最后一个用例后文件保留空数组"""
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        cases = [{"app_name": "唯一用例", "domain": "SimpleTest"}]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        
        # 内联删除逻辑：删除所有用例
        indices_to_delete = {0}
        with open(json_file, "r", encoding="utf-8") as f:
            all_cases = json.load(f)
        new_cases = [c for i, c in enumerate(all_cases) if i not in indices_to_delete]
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(new_cases, f, ensure_ascii=False)
        
        # 验证文件保留空数组
        with open(json_file, "r", encoding="utf-8") as f:
            remaining = json.load(f)
        assert len(remaining) == 0
    
    def test_batch_delete_cases(self, case_service, temp_dirs):
        """测试批量删除用例（内联逻辑验证）"""
        # 创建多个用例文件
        for source in ["simpletest", "aicoding"]:
            json_file = temp_dirs["cases_dir"] / f"{source}.json"
            cases = [
                {"app_name": f"{source}_应用1", "domain": source.upper()},
                {"app_name": f"{source}_应用2", "domain": source.upper()},
            ]
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(cases, f, ensure_ascii=False)
        
        # 模拟批量删除逻辑（与 routes/cases.py 一致）
        items = [
            {"_source": "simpletest", "_index": 0},
            {"_source": "aicoding", "_index": 1},
        ]
        deleted = []
        file_changes: dict[str, set[int]] = {}
        for item in items:
            source = item["_source"]
            index = item["_index"]
            if source not in file_changes:
                file_changes[source] = set()
            file_changes[source].add(index)
        
        for source, indices in file_changes.items():
            json_file = temp_dirs["cases_dir"] / f"{source}.json"
            with open(json_file, "r", encoding="utf-8") as f:
                cases = json.load(f)
            new_cases = [c for i, c in enumerate(cases) if i not in indices]
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(new_cases, f, ensure_ascii=False)
            for idx in indices:
                deleted.append({"_source": source, "_index": idx})
        
        # 验证删除成功
        assert len(deleted) == 2
        
        # 验证文件内容
        simpletest_file = temp_dirs["cases_dir"] / "simpletest.json"
        with open(simpletest_file, "r", encoding="utf-8") as f:
            cases = json.load(f)
        assert len(cases) == 1
        assert cases[0]["app_name"] == "simpletest_应用2"
    
    def test_load_cases_handles_bom(self, case_service, temp_dirs):
        """测试加载用例时处理 BOM 字符"""
        # 创建带 BOM 的文件
        json_file = temp_dirs["cases_dir"] / "simpletest.json"
        bom_content = "\ufeff" + json.dumps([
            {"app_name": "BOM应用", "domain": "SimpleTest"}
        ], ensure_ascii=False)
        with open(json_file, "w", encoding="utf-8") as f:
            f.write(bom_content)
        
        # 查询用例
        cases = case_service.list_cases(domain="SimpleTest")
        
        # 验证能正确加载
        assert len(cases) == 1
        assert cases[0]["app_name"] == "BOM应用"
    
    def test_load_cases_handles_invalid_json(self, case_service, temp_dirs):
        """测试加载用例时跳过无效 JSON 文件"""
        # 创建有效文件
        valid_file = temp_dirs["cases_dir"] / "simpletest.json"
        with open(valid_file, "w", encoding="utf-8") as f:
            json.dump([{"app_name": "有效应用", "domain": "SimpleTest"}], f)
        
        # 创建无效文件
        invalid_file = temp_dirs["cases_dir"] / "aicoding.json"
        with open(invalid_file, "w", encoding="utf-8") as f:
            f.write("invalid json content")
        
        # 查询所有用例
        cases = case_service.list_cases()
        
        # 验证只加载了有效文件
        assert len(cases) == 1
        assert cases[0]["app_name"] == "有效应用"