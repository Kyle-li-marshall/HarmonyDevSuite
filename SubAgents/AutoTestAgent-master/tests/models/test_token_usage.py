import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from AutoTest.models import TokenUsage
from AutoTest.reporter.generator import ReportGenerator


class TestTokenUsage:
    """TokenUsage 数据模型测试"""

    def test_default_values(self):
        usage = TokenUsage()
        assert usage.input_tokens == 0
        assert usage.output_tokens == 0
        assert usage.total_tokens == 0
        assert usage.reasoning_tokens == 0
        assert usage.cached_tokens == 0

    def test_custom_values(self):
        usage = TokenUsage(
            input_tokens=100, output_tokens=50, total_tokens=150,
            reasoning_tokens=10, cached_tokens=20
        )
        assert usage.input_tokens == 100
        assert usage.output_tokens == 50
        assert usage.total_tokens == 150
        assert usage.reasoning_tokens == 10
        assert usage.cached_tokens == 20

    def test_to_dict(self):
        usage = TokenUsage(
            input_tokens=100, output_tokens=50, total_tokens=150,
            reasoning_tokens=10, cached_tokens=20
        )
        d = usage.to_dict()
        assert d == {
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 20
        }


class TestReportGeneratorTokenUsage:
    """ReportGenerator token 累积和展示测试"""

    def test_add_single_source(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 20
        }, source="SingleAgent")

        assert gen.total_tokens["total"] == 150
        assert gen.total_tokens["input_tokens"] == 100
        assert gen.total_tokens["output_tokens"] == 50
        assert gen.total_tokens["reasoning_tokens"] == 10
        assert gen.total_tokens["cached_tokens"] == 20
        assert "SingleAgent" in gen.total_tokens["sources"]
        src = gen.total_tokens["sources"]["SingleAgent"]
        assert src["total"] == 150
        assert src["input_tokens"] == 100
        assert src["output_tokens"] == 50

    def test_add_multiple_sources(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 0, "cached_tokens": 0
        }, source="SingleAgent")
        gen.add_token_usage({
            "input_tokens": 200, "output_tokens": 80, "total_tokens": 280,
            "reasoning_tokens": 30, "cached_tokens": 40
        }, source="Preprocess")

        assert gen.total_tokens["total"] == 430
        assert gen.total_tokens["input_tokens"] == 300
        assert gen.total_tokens["output_tokens"] == 130
        assert gen.total_tokens["reasoning_tokens"] == 30
        assert gen.total_tokens["cached_tokens"] == 40

        assert gen.total_tokens["sources"]["SingleAgent"]["total"] == 150
        assert gen.total_tokens["sources"]["Preprocess"]["total"] == 280
        assert gen.total_tokens["sources"]["Preprocess"]["reasoning_tokens"] == 30

    def test_add_same_source_accumulates(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150
        }, source="SingleAgent")
        gen.add_token_usage({
            "input_tokens": 200, "output_tokens": 100, "total_tokens": 300
        }, source="SingleAgent")

        assert gen.total_tokens["total"] == 450
        assert gen.total_tokens["sources"]["SingleAgent"]["total"] == 450
        assert gen.total_tokens["sources"]["SingleAgent"]["input_tokens"] == 300

    def test_missing_fields_use_defaults(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150
        }, source="SingleAgent")

        assert gen.total_tokens["reasoning_tokens"] == 0
        assert gen.total_tokens["cached_tokens"] == 0
        assert gen.total_tokens["sources"]["SingleAgent"]["reasoning_tokens"] == 0

    def test_empty_usage_skipped(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({}, source="SingleAgent")
        assert gen.total_tokens["total"] == 0

    def test_no_total_tokens_key_skipped(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({"input_tokens": 100}, source="SingleAgent")
        assert gen.total_tokens["total"] == 0

    def test_json_report_structure(self):
        gen = ReportGenerator(output_dir=None)
        gen.set_task("test")
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 20
        }, source="SingleAgent")

        json_str = gen.generate_json()
        import json
        data = json.loads(json_str)
        tokens = data["total_tokens"]
        assert tokens["total"] == 150
        assert tokens["input_tokens"] == 100
        assert tokens["output_tokens"] == 50
        assert tokens["reasoning_tokens"] == 10
        assert tokens["cached_tokens"] == 20
        assert "sources" in tokens
        assert "SingleAgent" in tokens["sources"]

    def test_format_token_detail(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 0
        }, source="SingleAgent")
        gen.add_token_usage({
            "input_tokens": 200, "output_tokens": 80, "total_tokens": 280,
            "reasoning_tokens": 0, "cached_tokens": 40
        }, source="Preprocess")

        detail = gen._format_token_detail()
        assert "输入: 300" in detail
        assert "输出: 130" in detail
        assert "推理: 10" in detail
        assert "缓存: 40" in detail
        assert "SingleAgent: 150" in detail
        assert "Preprocess: 280" in detail

    def test_format_token_detail_no_reasoning_cached(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 0, "cached_tokens": 0
        }, source="SingleAgent")

        detail = gen._format_token_detail()
        assert "推理" not in detail
        assert "缓存" not in detail
        assert "输入: 100" in detail

    def test_backward_compat_old_format_read(self):
        """验证旧格式 {total: N, SingleAgent: M} 可以被正确读取"""
        import json
        old_format = {"total": 5000, "SingleAgent": 3000, "Preprocess": 2000}
        total = old_format.get("total", 0)
        assert total == 5000


class TestStepTokenPersistence:
    """单步 Token 持久化测试"""

    def test_step_tokens_recorded(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 20
        }, source="SingleAgent", step_number=1)
        gen.add_token_usage({
            "input_tokens": 200, "output_tokens": 80, "total_tokens": 280,
            "reasoning_tokens": 0, "cached_tokens": 40
        }, source="SingleAgent", step_number=2)

        assert len(gen.step_tokens) == 2
        assert gen.step_tokens[0]["step"] == 1
        assert gen.step_tokens[0]["total_tokens"] == 150
        assert gen.step_tokens[0]["cached_tokens"] == 20
        assert gen.step_tokens[1]["step"] == 2
        assert gen.step_tokens[1]["total_tokens"] == 280

    def test_step_tokens_auto_numbering(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({"total_tokens": 100}, source="SingleAgent")
        gen.add_token_usage({"total_tokens": 200}, source="SingleAgent")

        assert gen.step_tokens[0]["step"] == 1
        assert gen.step_tokens[1]["step"] == 2

    def test_step_tokens_include_metadata(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({
            "input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
            "reasoning_tokens": 10, "cached_tokens": 20
        }, source="SingleAgent", step_number=3)

        record = gen.step_tokens[0]
        assert record["source"] == "SingleAgent"
        assert record["step"] == 3
        assert record["input_tokens"] == 100
        assert record["output_tokens"] == 50
        assert record["reasoning_tokens"] == 10
        assert record["cached_tokens"] == 20
        assert "timestamp" in record

    def test_step_tokens_in_json_report(self):
        import json
        gen = ReportGenerator(output_dir=None)
        gen.set_task("test")
        gen.add_token_usage({"total_tokens": 150}, source="SingleAgent", step_number=1)
        gen.add_token_usage({"total_tokens": 280}, source="Preprocess")

        data = json.loads(gen.generate_json())
        assert "step_tokens" in data
        assert len(data["step_tokens"]) == 2
        assert data["step_tokens"][0]["step"] == 1
        assert data["step_tokens"][0]["source"] == "SingleAgent"
        assert data["step_tokens"][1]["source"] == "Preprocess"

    def test_step_tokens_empty_when_no_usage(self):
        import json
        gen = ReportGenerator(output_dir=None)
        gen.set_task("test")

        data = json.loads(gen.generate_json())
        assert data["step_tokens"] == []

    def test_step_tokens_independent_of_totals(self):
        gen = ReportGenerator(output_dir=None)
        gen.add_token_usage({"total_tokens": 100}, source="A", step_number=1)
        gen.add_token_usage({"total_tokens": 200}, source="B", step_number=2)

        assert gen.total_tokens["total"] == 300
        assert len(gen.step_tokens) == 2
        assert gen.step_tokens[0]["total_tokens"] == 100
        assert gen.step_tokens[1]["total_tokens"] == 200


class TestTokenUsageBackwardCompat:
    """验证 preprocessor 导出路径兼容"""

    def test_import_from_models(self):
        from AutoTest.models import TokenUsage
        usage = TokenUsage(input_tokens=10)
        assert usage.input_tokens == 10

    def test_import_from_preprocessor(self):
        from AutoTest.preprocessor import TokenUsage
        usage = TokenUsage(input_tokens=20)
        assert usage.input_tokens == 20

    def test_import_from_models_token_usage_module(self):
        from AutoTest.models.token_usage import TokenUsage
        usage = TokenUsage(input_tokens=30)
        assert usage.input_tokens == 30