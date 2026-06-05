import os.path

import pytest

from AutoTest.config import ConfigManager
from AutoTest.converter.script_convertor import ScriptConvertor


class TestScriptConvertor:

    @pytest.fixture(autouse=True)
    def setup(self):
       os.environ["no_proxy"] = "10.85.177.3"

    def test_extra_think_msg(self, res_json_path):
        input_text, think_msg = ScriptConvertor.extra_think_msg(str(res_json_path))
        print(input_text)
        print(think_msg)

    def test_convert_though_to_json(self, res_json_path, report_dir, app_config):
        input_text, think_msg = ScriptConvertor.extra_think_msg(str(res_json_path))
        res_json_path = ScriptConvertor.convert_though_to_json(input_text, think_msg, app_config, report_dir)
        print(res_json_path)

    def test_json_to_script(self, ai_json_path):
        res = ScriptConvertor.json_to_script(ai_json_path)
        print(res)

    @pytest.fixture
    def app_config(self):
        c = ConfigManager()
        c.load_file_config()
        return c.get_effective_config()

    @pytest.fixture
    def report_dir(self):
        return r"E:\Projects\DevEcoTesting\auto_test\AutoTest\reports\2026-03-24-12-01-28"

    @pytest.fixture
    def res_json_path(self, report_dir):
        return os.path.join(report_dir, "2026-03-24-12-03-31.json")

    @pytest.fixture
    def ai_json_path(self, report_dir):
        return os.path.join(report_dir, "ai_convert.json")