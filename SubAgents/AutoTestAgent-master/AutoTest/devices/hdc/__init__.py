"""HDC utilities for HarmonyOS device interaction."""

from .screenshot import get_screenshot
from .input import input_text, clear_text
from .apps import APP_PACKAGES, APP_ABILITIES, get_package_name
from .device import get_current_app, tap, double_tap, long_press, swipe, launch_app, back, home, reset_status

__all__ = [
    # Screenshot
    "get_screenshot",
    # input
    "input_text",
    "clear_text",
    # app info
    "APP_PACKAGES",
    "APP_ABILITIES",
    "get_package_name",
    # device
    "get_current_app",
    "tap",
    "double_tap",
    "long_press",
    "swipe",
    "launch_app",
    "back",
    "home",
    "reset_status"
]
