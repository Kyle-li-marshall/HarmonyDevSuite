#!/usr/bin/env python3
"""
test_intents.json → test_intents_en.json 翻译脚本

用法：
    python translate_intents.py <test_intents.json> [<output_dir>]

输入：test_intents.json（中文测试意图）
输出：test_intents_en.json（英文测试意图，同目录）

翻译策略：
- 调用 LLM API 将自然语言字段翻译为英文
- 翻译字段：steps, feature_path, domain, description, reason, block_reason
- 保持 JSON 结构、key 名、id/source_file/raw_identifier/statistics 等技术字段不变
- 从 runtime.yaml 读取 LLM API 配置
"""

import json
import os
import sys
import urllib.request
import urllib.error

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _find_runtime_yaml():
    """查找 runtime.yaml：优先 SUITE_ROOT 环境变量，其次从脚本位置向上找"""
    candidates = []
    # 1. SUITE_ROOT 环境变量（由后端 _agent_env 注入）
    suite_root = os.environ.get("SUITE_ROOT", "")
    if suite_root:
        candidates.append(os.path.join(suite_root, "Platform", "backend", "config", "runtime.yaml"))
    # 2. 从 cwd 查找
    candidates.append(os.path.join(os.getcwd(), "Platform", "backend", "config", "runtime.yaml"))
    candidates.append(os.path.join(os.getcwd(), "runtime.yaml"))
    # 3. 从脚本位置向上找（处理 symlink/copy 场景）
    p = os.path.dirname(os.path.abspath(__file__))
    for _ in range(8):
        candidates.append(os.path.join(p, "Platform", "backend", "config", "runtime.yaml"))
        p = os.path.dirname(p)
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return None


def _load_llm_config():
    """从 runtime.yaml 读取 multimodal_model 配置"""
    try:
        import yaml
    except ImportError:
        print("FAIL - PyYAML not available, cannot read runtime.yaml")
        sys.exit(1)

    yaml_path = _find_runtime_yaml()
    if not yaml_path:
        print("FAIL - runtime.yaml not found")
        sys.exit(1)

    with open(yaml_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    model_cfg = config.get("ui_visual_alignment", {}).get("multimodal_model", {})
    if not model_cfg.get("enabled", False):
        print("FAIL - multimodal_model not enabled in runtime.yaml")
        sys.exit(1)

    return {
        "base_url": model_cfg.get("base_url", ""),
        "api_key": model_cfg.get("api_key", ""),
        "model": model_cfg.get("name", ""),
        "temperature": model_cfg.get("temperature", 0.1),
        "max_tokens": 8192,
    }


def _call_llm(config, messages):
    """调用 OpenAI 兼容接口"""
    url = config["base_url"].rstrip("/") + "/chat/completions"
    payload = json.dumps({
        "model": config["model"],
        "messages": messages,
        "temperature": config["temperature"],
        "max_tokens": config["max_tokens"],
    }).encode("utf-8")

    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {config['api_key']}")

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print(f"FAIL - LLM API HTTP {e.code}: {err_body[:300]}")
        sys.exit(1)
    except Exception as e:
        print(f"FAIL - LLM API error: {e}")
        sys.exit(1)


# 需要翻译的字段名
TRANSLATABLE_FIELDS = ["steps", "feature_path", "domain", "description", "reason", "block_reason"]


def _collect_texts(intent_groups, texts_list):
    """从所有意图组中收集需要翻译的文本"""
    for group_key, intents in intent_groups.items():
        if not isinstance(intents, list):
            continue
        for intent in intents:
            if not isinstance(intent, dict):
                continue
            for field in TRANSLATABLE_FIELDS:
                val = intent.get(field, "")
                if val and isinstance(val, str):
                    texts_list.append(val)
                elif val and isinstance(val, list):
                    for item in val:
                        if isinstance(item, str):
                            texts_list.append(item)


def _apply_translations(intent_groups, translation_map):
    """递归替换所有自然语言字段"""
    idx = [0]
    for group_key, intents in intent_groups.items():
        if not isinstance(intents, list):
            continue
        for intent in intents:
            if not isinstance(intent, dict):
                continue
            for field in TRANSLATABLE_FIELDS:
                val = intent.get(field, "")
                if val and isinstance(val, str) and idx[0] < len(translation_map):
                    intent[field] = translation_map[idx[0]]
                    idx[0] += 1
                elif val and isinstance(val, list):
                    new_list = []
                    for item in val:
                        if isinstance(item, str) and idx[0] < len(translation_map):
                            new_list.append(translation_map[idx[0]])
                            idx[0] += 1
                        else:
                            new_list.append(item)
                    intent[field] = new_list


def _parse_numbered_line(line):
    """解析带行号的行，支持 '1. text', '1) text', '1: text', '1、text' 等格式"""
    line = line.strip()
    if not line:
        return None, None
    for prefix in ["```", "```json", "```text"]:
        if line.startswith(prefix):
            line = line[len(prefix):].strip()
    if line.endswith("```"):
        line = line[:-3].strip()
    import re
    m = re.match(r'^(\d+)[\.\)\:、]\s*(.+)$', line)
    if m:
        return int(m.group(1)) - 1, m.group(2)
    return None, None


def _batch_translate(items, config, batch_size=20):
    """分批翻译文本列表"""
    result = []
    total = len(items)
    for i in range(0, total, batch_size):
        batch = items[i:i + batch_size]
        batch_text = "\n".join(f"{idx+1}. {text}" for idx, text in enumerate(batch))
        prompt = (
            "Translate the following Chinese test-related texts to English. "
            "These are test steps, feature paths, domain names, descriptions, reasons, and block reasons. "
            "Output ONLY the translated lines, one per line, keeping the same numbering format 'N. translated'. "
            "Do NOT translate file paths, code identifiers, or technical terms—only natural language.\n\n"
            f"{batch_text}"
        )
        messages = [
            {"role": "system", "content": "You are a professional translator for software testing content. Output ONLY the translated text lines with numbering, no extra commentary, no markdown fences."},
            {"role": "user", "content": prompt},
        ]
        reply = _call_llm(config, messages)
        lines = reply.strip().splitlines()
        batch_result = [""] * len(batch)
        parsed = 0
        for line in lines:
            idx, text = _parse_numbered_line(line)
            if idx is not None and 0 <= idx < len(batch):
                batch_result[idx] = text
                parsed += 1
        # Fallback: 按行号顺序匹配
        if parsed == 0 and len(lines) >= len(batch):
            for idx, line in enumerate(lines):
                if idx < len(batch):
                    batch_result[idx] = line.strip()
            parsed = len(batch)
        result.extend(batch_result)
        print(f"INFO - Translated batch {i//batch_size + 1}/{(total + batch_size - 1)//batch_size} ({parsed}/{len(batch)} parsed)")
    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: python translate_intents.py <test_intents.json> [<output_dir>]")
        sys.exit(1)

    input_path = sys.argv[1]
    if not os.path.isfile(input_path):
        print(f"FAIL - Input file not found: {input_path}")
        sys.exit(1)

    output_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(input_path)
    output_path = os.path.join(output_dir, "test_intents_en.json")

    # 加载中文测试意图
    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 意图组
    intent_groups = {
        "independent_intents": data.get("independent_intents", []),
        "setup_intents": data.get("setup_intents", []),
        "dependent_intents": data.get("dependent_intents", []),
        "blocked_intents": data.get("blocked_intents", []),
    }

    # 收集所有需要翻译的文本
    texts = []
    _collect_texts(intent_groups, texts)

    if not texts:
        print("FAIL - No translatable texts found in test_intents.json")
        sys.exit(1)

    print(f"INFO - Found {len(texts)} texts to translate")

    # 加载 LLM 配置
    config = _load_llm_config()
    print(f"INFO - Using model: {config['model']}")

    # 分批翻译
    translation_map = _batch_translate(texts, config)

    # 应用翻译
    _apply_translations(intent_groups, translation_map)

    # 更新 data 中的意图组
    data["independent_intents"] = intent_groups["independent_intents"]
    data["setup_intents"] = intent_groups["setup_intents"]
    data["dependent_intents"] = intent_groups["dependent_intents"]
    data["blocked_intents"] = intent_groups["blocked_intents"]

    # 写入英文产物
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"PASS - Translated test intents saved to: {output_path}")
    print(f"INFO - Translated {len(translation_map)}/{len(texts)} texts")


if __name__ == "__main__":
    main()
