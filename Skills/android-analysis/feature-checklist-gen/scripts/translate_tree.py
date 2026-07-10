#!/usr/bin/env python3
"""
feature_tree.json → feature_tree_en.json 翻译脚本

用法：
    python translate_tree.py <feature_tree.json> [<output_dir>]

输入：feature_tree.json（中文功能树）
输出：feature_tree_en.json（英文功能树，同目录）

翻译策略：
- 调用 LLM API 将所有 name 字段翻译为英文
- 保持 JSON 结构、key 名、source_files/raw_identifier/level 等技术字段不变
- 从 runtime.yaml 读取 LLM API 配置
"""

import json
import os
import sys
import urllib.request
import urllib.error

DEFAULT_LLM_REQUEST_TIMEOUT_SECONDS = 600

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
        with urllib.request.urlopen(req, timeout=DEFAULT_LLM_REQUEST_TIMEOUT_SECONDS) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print(f"FAIL - LLM API HTTP {e.code}: {err_body[:300]}")
        sys.exit(1)
    except Exception as e:
        print(f"FAIL - LLM API error: {e}")
        sys.exit(1)


def _collect_names(nodes, names_list):
    """递归收集所有 name 字段"""
    for node in nodes:
        name = node.get("name", "")
        if name:
            names_list.append(name)
        children = node.get("children", [])
        if children:
            _collect_names(children, names_list)


def _apply_translations(nodes, translation_map):
    """递归替换 name 字段"""
    for node in nodes:
        name = node.get("name", "")
        if name and name in translation_map:
            node["name"] = translation_map[name]
        children = node.get("children", [])
        if children:
            _apply_translations(children, translation_map)


def _parse_numbered_line(line):
    """解析带行号的行，支持 '1. text', '1) text', '1: text', '1、text' 等格式"""
    line = line.strip()
    if not line:
        return None, None
    # 去掉 markdown 前后缀
    for prefix in ["```", "```json", "```text"]:
        if line.startswith(prefix):
            line = line[len(prefix):].strip()
    if line.endswith("```"):
        line = line[:-3].strip()
    # 尝试多种分隔符
    import re
    m = re.match(r'^(\d+)[\.\)\:、]\s*(.+)$', line)
    if m:
        return int(m.group(1)) - 1, m.group(2)
    return None, None


def _batch_translate(items, config, batch_size=50):
    """分批翻译文本列表"""
    result = {}
    total = len(items)
    for i in range(0, total, batch_size):
        batch = items[i:i + batch_size]
        batch_text = "\n".join(f"{idx+1}. {text}" for idx, text in enumerate(batch))
        prompt = (
            "Translate the following Chinese function/feature names to English. "
            "Output ONLY the translated lines, one per line, keeping the same numbering format 'N. translated'. "
            "Do NOT translate file paths or code identifiers—only natural language names.\n\n"
            f"{batch_text}"
        )
        messages = [
            {"role": "system", "content": "You are a professional translator. Output ONLY the translated text lines with numbering, no extra commentary, no markdown fences."},
            {"role": "user", "content": prompt},
        ]
        reply = _call_llm(config, messages)
        lines = reply.strip().splitlines()
        parsed = 0
        for line in lines:
            idx, text = _parse_numbered_line(line)
            if idx is not None and 0 <= idx < len(batch):
                result[batch[idx]] = text
                parsed += 1
        # Fallback: 如果解析失败，尝试按行号顺序匹配
        if parsed == 0 and len(lines) >= len(batch):
            for idx, line in enumerate(lines):
                if idx < len(batch):
                    result[batch[idx]] = line.strip()
            parsed = len(batch)
        print(f"INFO - Translated batch {i//batch_size + 1}/{(total + batch_size - 1)//batch_size} ({parsed}/{len(batch)} parsed)")
    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: python translate_tree.py <feature_tree.json> [<output_dir>]")
        sys.exit(1)

    input_path = sys.argv[1]
    if not os.path.isfile(input_path):
        print(f"FAIL - Input file not found: {input_path}")
        sys.exit(1)

    output_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(input_path)
    output_path = os.path.join(output_dir, "feature_tree_en.json")

    # 加载中文功能树
    with open(input_path, "r", encoding="utf-8") as f:
        tree_data = json.load(f)

    # 收集所有需要翻译的 name
    names = []
    tree_nodes = tree_data.get("tree", [])
    _collect_names(tree_nodes, names)
    app_name = tree_data.get("app_name", "")
    if app_name and app_name != "App":
        names.append(app_name)

    if not names:
        print("FAIL - No translatable names found in feature_tree.json")
        sys.exit(1)

    print(f"INFO - Found {len(names)} names to translate")

    # 加载 LLM 配置
    config = _load_llm_config()
    print(f"INFO - Using model: {config['model']}")

    # 分批翻译
    translation_map = _batch_translate(names, config)

    # 应用翻译
    _apply_translations(tree_nodes, translation_map)
    if app_name and app_name != "App" and app_name in translation_map:
        tree_data["app_name"] = translation_map[app_name]

    # 写入英文产物
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(tree_data, f, indent=2, ensure_ascii=False)

    print(f"PASS - Translated feature tree saved to: {output_path}")
    print(f"INFO - Translated {len(translation_map)}/{len(names)} names")


if __name__ == "__main__":
    main()
