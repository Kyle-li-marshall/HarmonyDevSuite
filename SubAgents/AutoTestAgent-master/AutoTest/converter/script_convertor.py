import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

from PIL import Image
from openai import OpenAI

from AutoTest.config import AppConfig, ConfigManager
from AutoTest.converter.script_prompt import SCRIPT_SYSTEM_PROMPT
from AutoTest.logger import logger


def form_action_by_qwen(desc: str, think_message: str, client: OpenAI, app_config: AppConfig):
    message = f"""
任务目的：{desc}。
思考过程如下：{think_message}
注意：仅参考上述信息，不要重复输出或解释上述信息。
    """
    messages = [
        {
            "role": "system",
            "content": SCRIPT_SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": [
                {"type": "text", "text": message}
            ]
        }
    ]
    # 调用模型
    response = client.chat.completions.create(
        model=app_config.decision_model_name,
        messages=messages,
        timeout=300
    )

    # 输出结果
    return response.choices[0].message.content


ACTION_TYPE_DICT = {
    "tap": "click",
    "doubletap": "double_click",
    "longpress": "long_press",
    "type": "set_text",
    "back": "back",
    "swipe": "swipe"
}


def trans_point(element, screen_width, screen_height):
    x = int(element[0] / 1000 * screen_width)
    y = int(element[1] / 1000 * screen_height)
    return [x, y]


def trans_action_type_params(action, screen_width, screen_height):
    action_type = action['action_type']
    action_type = action_type.replace(" ", "").lower()
    action_params = action['action_params']
    if action_type in ['tap', 'doubletap', 'longpress']:
        form_action_type = ACTION_TYPE_DICT[action_type]
        form_action_params = {
            "point": trans_point(action_params['element'], screen_width, screen_height),
        }
    elif action_type == 'swipe':
        form_action_type = ACTION_TYPE_DICT[action_type]
        form_action_params = {
            "track": [
                trans_point(action_params['start'], screen_width, screen_height),
                trans_point(action_params['end'], screen_width, screen_height)
            ]
        }
    elif action_type == 'type':
        form_action_type = ACTION_TYPE_DICT[action_type]
        form_action_params = {
            "point": [100, 100],
            "text": action_params["text"],
        }

    elif action_type == 'back':
        form_action_type = ACTION_TYPE_DICT[action_type]
        form_action_params = action_params
    else:
        form_action_type = action_type
        form_action_params = action_params
    action['action_type'] = form_action_type
    action['action_params'] = form_action_params


class ScriptConvertor:

    case_prefix: str = "TestCase_"

    @classmethod
    def generate_script(cls, res_json: str, app_config: AppConfig, report_dir: str):
        """
        1. 读取事件报告 json，提取思考信息和操作信息
        2. 思考+操作发送给规划模型，请求生成结构化 json
        3. 结构化 json 转 hypium 脚本
        Args:
            res_json: 报告生成的 json 路径
            app_config: 项目配置
            report_dir: 报告所在目录

        Returns:

        """
        logger.info("开始生成测试脚本")
        try:
            input_text, think_msg = cls.extra_think_msg(res_json)
            logger.info(f"解析当前任务 {input_text}")
            ai_convert_path = cls.convert_though_to_json(input_text, think_msg, app_config, report_dir)
            logger.info(f"ai 输出 json 路径: {ai_convert_path}")
            script_save_path = cls.json_to_script(ai_convert_path)
            logger.info(f"脚本保存在目录: {script_save_path}")
        except Exception as e:
            logger.error(f"测试脚本生成异常: {e}", exc_info=e)

    @classmethod
    def json_to_script(cls, ai_json_dict: str | Path, java_path: str = "java"):
        record_jar = os.path.join(os.path.dirname(__file__), "record.jar")
        cmd_list = [java_path, "-jar", record_jar,
                    ai_json_dict, os.path.dirname(ai_json_dict), ai_json_dict,
                    "true", "true", "true", "true"]
        res = subprocess.run(cmd_list, encoding="utf-8")
        return os.path.dirname(ai_json_dict)

    @classmethod
    def convert_though_to_json(cls, input_text: str, think_message: str, app_config: AppConfig, report_dir: str):
        decision_client = OpenAI(
            base_url=app_config.decision_base_url,
            api_key=app_config.decision_api_key
        )
        for i in range(3):
            content = form_action_by_qwen(input_text, think_message, decision_client, app_config)
            try:
                for marker in ["think>", "thinking>"]:
                    if marker in content:
                        content = content[content.rfind(marker) + len(marker):]
                content = content[content.find("{"):content.rfind("}") + 1]
                data = json.loads(content)

                image_dir = os.path.join(report_dir, 'screenPath')
                image_file_name = os.listdir(image_dir)[0]
                image_file_path = os.path.join(image_dir, image_file_name)
                screen_width, screen_height = Image.open(image_file_path).size

                for action in data['actions']:
                    before_action_screenshot = action['before_action_screenshot']
                    after_action_screenshot = action['after_action_screenshot']
                    action['before_action_layout'] = before_action_screenshot.replace('.jpeg', '.json')
                    action['after_action_layout'] = after_action_screenshot.replace('.jpeg', '.json')
                    trans_action_type_params(action, screen_width, screen_height)
                case_name = cls._generate_case_name(report_dir)
                logger.info(f"当前测试脚本用例名: {case_name}")
                ai_convert_data = json.dumps({
                    "app_name": data.get("app_name"),
                    "desc": input_text,
                    "scene_num": case_name,
                    "path": input_text,
                    "convert_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "actions": data['actions']
                }, ensure_ascii=False, indent=4)
                ai_convert_path = Path(report_dir).joinpath("ai_convert.json")
                ai_convert_path.write_text(ai_convert_data, encoding="utf-8")
                return ai_convert_path
            except Exception as e:
                logger.error(f"模型请求解析异常, 输出: {content}", exc_info=e)
        raise RuntimeError("生成结构化 json 失败")

    @classmethod
    def extra_think_msg(cls, json_file_path: str) -> tuple[str, str]:
        try:
            # 读取JSON文件
            with open(json_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            input_text: str = data.get("task").strip()
            think_msgs = []
            if 'events' in data:
                for event in data['events']:
                    if event.get('event_type') == 'glm_thinking':
                        screenshot_path = event.get("screenshot_path", None)
                        think_msgs.append(f"screenshot_path: {screenshot_path}")
                        content = event.get("content", None)
                        think_msgs.append(f"content: {content}")
                    if event.get('event_type') == 'glm_action':
                        action = event.get("data", {}).get("action")
                        think_msgs.append(f"action: {action}")
            return input_text, "\n--------------------------------\n".join(think_msgs)

        except FileNotFoundError:
            logger.error(f"错误：文件 '{json_file_path}' 不存在")
            return "", ""
        except json.JSONDecodeError:
            logger.error(f"错误：文件 '{json_file_path}' 不是有效的JSON格式")
            return "", ""
        except Exception as e:
            logger.error(f"错误：处理文件时发生异常 - {e}", exc_info=e)
            return "", ""

    @classmethod
    def _generate_case_name(cls, report_dir: str):
        id_index = 1
        while True:
            case_name = cls.case_prefix + str(id_index).zfill(4)
            if os.path.exists(os.path.join(report_dir, case_name)):
                id_index += 1
                continue
            return case_name




