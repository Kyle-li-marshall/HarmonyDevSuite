"""
Utils 模块测试

测试文件工具和报告解析工具
"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from utils.file_utils import _sanitize_filename


class TestFileUtils:
    """文件工具测试"""
    
    def test_sanitize_filename_basic(self):
        """测试基本的文件名清理"""
        filename = "test_file.txt"
        result = _sanitize_filename(filename)
        
        assert result == "test_file.txt"
    
    def test_sanitize_filename_with_invalid_chars(self):
        """测试清理包含非法字符的文件名"""
        invalid_chars = '/\\:*?"<>|'
        
        for char in invalid_chars:
            filename = f"test{char}file.txt"
            result = _sanitize_filename(filename)
            
            assert char not in result
            assert '_' in result
    
    def test_sanitize_filename_chinese(self):
        """测试中文文件名保持不变"""
        filename = "测试文件_报告.txt"
        result = _sanitize_filename(filename)
        
        assert result == "测试文件_报告.txt"
    
    def test_sanitize_filename_mixed(self):
        """测试混合字符文件名"""
        filename = "测试/test:报告\\文件.txt"
        result = _sanitize_filename(filename)
        
        assert '/' not in result
        assert ':' not in result
        assert '\\' not in result
        assert "测试" in result
        assert "报告" in result
        assert "文件" in result


class TestReportUtils:
    """报告工具测试"""
    
    @pytest.fixture
    def temp_dir(self):
        """创建临时目录"""
        temp = tempfile.mkdtemp()
        yield Path(temp)
        
        import shutil
        shutil.rmtree(temp, ignore_errors=True)
    
    def test_check_case_result_pass_from_html(self, temp_dir):
        """测试从 HTML 报告识别 PASS"""
        from utils.report_utils import _check_case_result
        
        # 创建 HTML 文件
        html_file = temp_dir / "report.html"
        html_content = """
        <html>
        <body>
        <div class="status-pass">PASS</div>
        </body>
        </html>
        """
        html_file.write_text(html_content, encoding="utf-8")
        
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "PASS"
        assert reason == ""
    
    def test_check_case_result_fail_from_html(self, temp_dir):
        """测试从 HTML 报告识别 FAIL"""
        from utils.report_utils import _check_case_result
        
        # 创建 HTML 文件
        html_file = temp_dir / "report.html"
        html_content = """
        <html>
        <body>
        <div class="status-fail">FAIL</div>
        <div class="failure-reason">测试失败原因</div>
        </body>
        </html>
        """
        html_file.write_text(html_content, encoding="utf-8")
        
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "FAIL"
        assert "失败" in reason or "reason" in reason
    
    def test_check_case_result_pass_from_log(self, temp_dir):
        """测试从日志文件识别 PASS"""
        from utils.report_utils import _check_case_result
        
        # 创建日志文件（无 HTML）
        log_file = temp_dir / "agent.log"
        log_content = "任务结果：通过\n执行成功"
        log_file.write_text(log_content, encoding="utf-8")
        
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "PASS"
    
    def test_check_case_result_fail_from_log(self, temp_dir):
        """测试从日志文件识别 FAIL"""
        from utils.report_utils import _check_case_result
        
        # 创建日志文件
        log_file = temp_dir / "agent.log"
        log_content = "任务结果：不通过\n原因：元素定位失败"
        log_file.write_text(log_content, encoding="utf-8")
        
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "FAIL"
        assert "原因" in reason or "定位" in reason
    
    def test_check_case_result_unknown(self, temp_dir):
        """测试无法确定结果"""
        from utils.report_utils import _check_case_result
        
        # 空目录，无报告文件
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "UNKNOWN"
        assert "无法" in reason or "确定" in reason
    
    def test_check_case_result_nested_log_file(self, temp_dir):
        """测试嵌套目录中的日志文件"""
        from utils.report_utils import _check_case_result
        
        # 创建嵌套目录结构
        nested_dir = temp_dir / "2026-01-01" / "10-00-00"
        nested_dir.mkdir(parents=True, exist_ok=True)
        
        # 在嵌套目录中创建日志
        log_file = nested_dir / "agent.log"
        log_content = "任务结果：通过"
        log_file.write_text(log_content, encoding="utf-8")
        
        result, reason = _check_case_result(str(temp_dir))
        
        assert result == "PASS"
    
    def test_find_agent_log(self, temp_dir):
        """测试查找 agent.log 文件"""
        from utils.report_utils import _find_agent_log
        
        # 创建多个日志文件（不同大小）
        log1 = temp_dir / "agent.log"
        log1.write_text("小日志", encoding="utf-8")
        
        nested_dir = temp_dir / "subdir"
        nested_dir.mkdir()
        log2 = nested_dir / "agent.log"
        log2.write_text("大日志内容" * 100, encoding="utf-8")
        
        # 应返回最大的日志文件
        result = _find_agent_log(temp_dir)
        
        assert result is not None
        assert result.name == "agent.log"
        assert result.stat().st_size > log1.stat().st_size
    
    def test_find_agent_log_empty_files(self, temp_dir):
        """测试处理空日志文件"""
        from utils.report_utils import _find_agent_log
        
        # 创建空日志文件
        log1 = temp_dir / "agent.log"
        log1.write_text("", encoding="utf-8")
        
        nested_dir = temp_dir / "subdir"
        nested_dir.mkdir()
        log2 = nested_dir / "agent.log"
        log2.write_text("有效内容", encoding="utf-8")
        
        # 应返回有内容的日志文件
        result = _find_agent_log(temp_dir)
        
        assert result is not None
        assert result.stat().st_size > 0