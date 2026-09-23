"""perception.media_logger 模型输入媒体文件名打印契约测试。"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from AutoTest.execution.perception.media_logger import log_model_input_media


def _screenshot(screenshot_path=None):
    return SimpleNamespace(
        base64_data="img",
        layout_data="{}",
        width=100,
        height=200,
        screenshot_path=screenshot_path,
    )


def _report_generator(layout_path=""):
    rg = MagicMock()
    rg.get_layout_path = MagicMock(return_value=layout_path)
    return rg


class TestLogModelInputMedia:
    @patch("AutoTest.execution.perception.media_logger.logger")
    def test_none_screenshot_logs_no_media(self, mock_logger):
        log_model_input_media(None)
        mock_logger.info.assert_called_once_with("[ModelInput] No screenshot passed to model")

    @patch("AutoTest.execution.perception.media_logger.logger")
    def test_logs_screenshot_and_layout_filenames(self, mock_logger):
        screenshot = _screenshot(r"C:\reports\screenPath\step_1_20260827_101010_123456.jpeg")
        rg = _report_generator(r"C:\reports\screenPath\step_1_20260827_101010_123456.json")

        log_model_input_media(screenshot, rg)

        rg.get_layout_path.assert_called_once_with(r"C:\reports\screenPath\step_1_20260827_101010_123456.jpeg")
        mock_logger.info.assert_called_once_with(
            "[ModelInput] Screenshot: step_1_20260827_101010_123456.jpeg | Layout: step_1_20260827_101010_123456.json"
        )

    @patch("AutoTest.execution.perception.media_logger.logger")
    def test_logs_screenshot_only_without_report_generator(self, mock_logger):
        screenshot = _screenshot(r"C:\reports\screenPath\step_2_x.jpeg")

        log_model_input_media(screenshot, None)

        mock_logger.info.assert_called_once_with("[ModelInput] Screenshot: step_2_x.jpeg")

    @patch("AutoTest.execution.perception.media_logger.logger")
    def test_logs_screenshot_only_when_layout_not_recorded(self, mock_logger):
        screenshot = _screenshot(r"C:\reports\screenPath\step_3_x.jpeg")
        rg = _report_generator("")

        log_model_input_media(screenshot, rg)

        mock_logger.info.assert_called_once_with("[ModelInput] Screenshot: step_3_x.jpeg")

    @patch("AutoTest.execution.perception.media_logger.logger")
    def test_logs_unsaved_when_screenshot_path_missing(self, mock_logger):
        screenshot = _screenshot(None)
        rg = _report_generator("should_not_be_quoted.json")

        log_model_input_media(screenshot, rg)

        rg.get_layout_path.assert_not_called()
        mock_logger.info.assert_called_once_with("[ModelInput] Screenshot: <unsaved>")
