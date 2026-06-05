import json
import asyncio
from hypium import UiDriver

from agents import function_tool
from ..layered_agent_cli.agent_registry import agent_registry
from ..utils.utils import normalize_coord

# 在模块顶部创建一个注册表
EXECUTE_TOOL_REGISTRY = {}


def collect_function_tool(func):
    """
    收集并注册 function_tool 函数
    """
    # 先应用装饰器，得到装饰后的对象
    decorated_func = function_tool(func)
    # 将装饰后的函数存储到注册表
    EXECUTE_TOOL_REGISTRY[func.__name__] = decorated_func
    return decorated_func


def get_registered_tools():
    """
    获取所有注册的工具函数列表
    """
    return list(EXECUTE_TOOL_REGISTRY.values())


def get_driver() -> UiDriver:
    executor_agent = agent_registry.get_executor_agent()
    hdc_device = executor_agent.device
    return hdc_device.driver


def _swipe(start: tuple[float, float], end: tuple[float, float]) -> str:
    driver = get_driver()
    driver.slide(start, end)
    return json.dumps({
        "action": "swipe",
        "start": start,
        "end": end,
        "message": "swipe {} to {} successfully".format(start, end)
    })


@collect_function_tool
async def swipe(start_x: float, start_y: float, end_x: float, end_y: float) -> str:
    """
    执行滑动操作。滑动方向取决于起始点 start 和终点 end 的坐标关系：
    注意：坐标参数 (start_x, start_y, end_x, end_y) 必须是 0.0 到 1.0 之间的相对百分比坐标。
    例如：start_x=0.5 代表屏幕宽度的中间位置。
    """
    start_x = normalize_coord(start_x)
    start_y = normalize_coord(start_y)
    end_x = normalize_coord(end_x)
    end_y = normalize_coord(end_y)
    return await asyncio.to_thread(_swipe, (start_x, start_y), (end_x, end_y))


def _click(point: tuple[float, float]):
    driver = get_driver()
    driver.touch(point)
    return json.dumps({
        "action": "click",
        "point": point,
        "message": "click {} successfully".format(point)
    })


@collect_function_tool
async def click(x: float, y: float):
    """
    点击屏幕上的指定位置。
    注意：坐标参数 (x, y) 必须是 0.0 到 1.0 之间的相对百分比坐标。
    例如：x=0.5, y=0.5 代表点击屏幕中心。
    """
    x = normalize_coord(x)
    y = normalize_coord(y)
    return await asyncio.to_thread(_click, (x, y))


def _double_click(point: tuple[float, float]):
    driver = get_driver()
    driver.touch(point, mode="double")
    return json.dumps({
        "action": "double_click",
        "point": point,
        "message": "double click {} successfully".format(point)
    })


@collect_function_tool
async def double_click(x: float, y: float):
    """
    双击屏幕上的指定位置。
    注意：坐标参数 (x, y) 必须是 0.0 到 1.0 之间的相对百分比坐标。
    例如：x=0.5, y=0.5 代表双击屏幕中心。
    """
    x = normalize_coord(x)
    y = normalize_coord(y)
    return await asyncio.to_thread(_double_click, (x, y))


def _long_press(point: tuple[float, float]):
    driver = get_driver()
    driver.touch(point, mode="long")
    return json.dumps({
        "action": "long_press",
        "point": point,
        "message": "long press {} successfully".format(point)
    })


@collect_function_tool
async def long_press(x: float, y: float):
    """
    长按屏幕上的指定位置。
    注意：坐标参数 (x, y) 必须是 0.0 到 1.0 之间的相对百分比坐标。
    例如：x=0.5, y=0.5 代表长按屏幕中心。
    """
    x = normalize_coord(x)
    y = normalize_coord(y)
    return await asyncio.to_thread(_long_press, (x, y))


def _input_text(text: str) -> str:
    driver = get_driver()
    from AutoTest.devices.hdc.input import type_text
    type_text(driver, text)
    return json.dumps({
        "action": "input_text",
        "text": text,
        "message": "input text {} successfully".format(text)
    })


@collect_function_tool
async def input_text(text: str) -> str:
    """输入文本"""
    return await asyncio.to_thread(_input_text, text)


def _clear_text() -> str:
    driver = get_driver()
    from AutoTest.devices.hdc.input import clear_text
    clear_text(driver)
    return json.dumps({
        "action": "clear_text",
        "message": "clear text successfully"
    })


@collect_function_tool
async def clear_text() -> str:
    """清楚文本"""
    return await asyncio.to_thread(_clear_text)
