"""Screenshot utilities for capturing HarmonyOS device screen."""

import base64
import os
import tempfile
import uuid
from dataclasses import dataclass
from io import BytesIO

from PIL import Image
from hypium import UiDriver
from AutoTest.logger import logger


@dataclass
class Screenshot:
    """Represents a captured screenshot."""

    base64_data: str
    layout_data: str
    width: int
    height: int
    is_sensitive: bool = False


def get_screenshot(driver: UiDriver | None = None, with_layout=True) -> Screenshot:
    """
    Capture a screenshot from the connected HarmonyOS device.

    Args:
        driver: Optional HDC device ID for multi-device setups
        with_layout: 是否同时获取layout信息

    Returns:
        Screenshot object containing base64 data and dimensions.

    Note:
        If the screenshot fails (e.g., on sensitive screens like payment pages),
        a black fallback image is returned with is_sensitive=True.
    """
    try:
        page = driver.UiTree.dump_page_info(tempfile.gettempdir(), layout=with_layout)

        if not os.path.exists(page.screenshot_path):
            return _create_fallback_screenshot(is_sensitive=False)

        # Read JPEG image and convert to PNG for model inference
        # PIL automatically detects the image format from file content
        img = Image.open(page.screenshot_path)
        width, height = img.size

        buffered = BytesIO()
        img.save(buffered, format="jpeg")
        base64_data = base64.b64encode(buffered.getvalue()).decode("utf-8")

        # Cleanup
        os.remove(page.screenshot_path)

        layout_data = ""
        if with_layout:
            try:
                with open(page.layout_path, "r", encoding="utf-8") as f:
                    layout_data = f.read()
            except Exception as e:
                logger.error(f"Layout error: {e}")
                layout_data = ""
            os.remove(page.layout_path)

        return Screenshot(
            base64_data=base64_data, layout_data=layout_data, width=width, height=height, is_sensitive=False
        )

    except Exception as e:
        logger.error(f"Screenshot error: {e}")
        return _create_fallback_screenshot(is_sensitive=False)


def _create_fallback_screenshot(is_sensitive: bool) -> Screenshot:
    """Create a black fallback image when screenshot fails."""
    default_width, default_height = 1080, 2400

    black_img = Image.new("RGB", (default_width, default_height), color="black")
    buffered = BytesIO()
    black_img.save(buffered, format="PNG")
    base64_data = base64.b64encode(buffered.getvalue()).decode("utf-8")

    return Screenshot(
        base64_data=base64_data,
        layout_data="",
        width=default_width,
        height=default_height,
        is_sensitive=is_sensitive,
    )
