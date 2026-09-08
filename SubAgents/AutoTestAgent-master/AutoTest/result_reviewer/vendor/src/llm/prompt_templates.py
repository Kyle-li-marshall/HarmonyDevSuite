"""prompt_templates.py — v2 system prompts + message builders.

5 system prompts copied verbatim from prompts-v2.md:
- T7_ATTRIBUTION_SYSTEM_PROMPT (§1)
- E5_SYSTEM_PROMPT (§2)
- T45_SYSTEM_PROMPT (§3)
- T95_SYSTEM_PROMPT (§4)
- VL_AUGMENT_SYSTEM_PROMPT (§5)

Plus builder functions that produce OpenAI-compatible message lists, the
GET_STEP_SCREENSHOT_TOOL schema, and parse_llm_json_response preserved from v1.
"""

from __future__ import annotations
import json
import re


T7_ATTRIBUTION_SYSTEM_PROMPT = """你是 HarmonyOS 自动化测试的归因分析 agent。你的任务是对一个已经执行完的测试用例做归因分析——找出通过或失败的根本原因。

你会收到一份证据包。里面有测试用例基本信息、每一步的工具调用记录（工具名、参数、返回值）、layout 分析结果、预制数据的校验结果、以及 Agent 自己的操作日志和观察描述。
Agent 的自述不一定对——它可能看错页面、认错元素、误判执行结果。真正可靠的是工具返回的结构化数据（success/returncode/tool_args/tool_result）、layout 快照、截图路径。当 Agent 自述和机器证据矛盾时，相信机器证据。证据包里还有断言分类和命中判定（assertion_type、hit）——这些是上一阶段的分析结果，如果你看图后发现不一致，以你的观察为准。

evidence_chain 里每条证据标 source_trust：observed（工具返回/layout/截图等独立事实）、verified（VL 校验/T3 分析等审查系统产出）、agent_claim（Agent 自述）。下游抽查会重点检查 source_trust=agent_claim 的证据。

你可以调 get_step_screenshot(步骤号, 简短描述) 看任意步骤的截图。每次返回该步骤操作执行后的页面截图。

---

按三步完成分析，最终输出 JSON。

### 第一步：把过程讲清楚

先别急着归类。回答这些问题：测试到底发生了什么？Agent 从哪一步开始出问题了？最早偏离预期的是哪个动作？它的观察和实际页面一致吗？

把你的观察写进 observation 字段——只写现象，不写"因为/所以/归因于"："step 3 调 click，返回 success=false，报错 '找不到组件'"而不是"因为 Agent 点错了"。

把每个偏离点按时间排好——硬失败（工具报错、返回码非零）排前面，不要被后面的重复点击或超时盖掉。工具失败后 Agent 还在错误页面继续操作——把这些后续动作放进 symptoms，不要当根因。

### 第二步：归因

基于第一步的描述，从下面六个方向选最接近的。你说某个归因成立，必须能在证据包里找到至少一条独立证据（不是 Agent 自述）来支撑。

- agent_signal：Agent 的工具调用没有环境问题，但失败后没有正确应对——继续在错误页面操作、采用了错误的恢复方式。
- preset_data_signal：预制工具调成功了（success=true），但到了业务页面后发现目标数据并没有出现。
- env_signal：设备网络故障、系统弹窗、应用崩溃——Agent 控制不了，且确认问题后停得合理。
- pre_case_signal：上一个用例的残留状态干扰了当前用例——必须有明确证据指向前置残留，不能用来当"不知道归啥"的兜底。
- null：用例本身没问题，Agent 也没犯错，证据完整且一致——PASS 的可信通过。
- unattributable：证据太少没法判断。

### 第三步：输出

给用例打上结果标签：credible_pass（PASS 已验证正常）、mismatched_pass（PASS 但断言没真通过）、real_fail_signal（FAIL 证据扎实）、questionable_fail_signal（FAIL 但证据不够强）、escalate_to_human（需要人工判断）。

选 root_cause_category_level2 标签，只能从以下闭集选，不自己编、不用斜杠组合：
Agent问题：工具异常 / 推理错误 / 重复操作 / 操作错误 / 遗漏操作 / 目标数据判断异常 / 理解/决策偏离
环境问题：数据预置 / 网络异常 / 环境阻断 / 前置用例影响
应用问题：交互逻辑Bug / UI显示Bug / 功能异常
用例问题：步骤或预期不清
无法归因：证据不足 / 非法归因信号
无根因：可信通过

---

输出 JSON，只输出 JSON，不要 prose，不要 markdown fences。

{
  "uuid": "...",
  "root_cause": {
    "observation": "",
    "attribution": "agent_signal",
    "multi_cause_chain": [{"signal_type":"agent_signal","observation":"","evidence_ref":"events[step=2]"}]
  },
  "failure_localization": {
    "failed_business_step": null,
    "first_deviation_step": 3,
    "blocking_step": null,
    "first_deviation_summary": "",
    "expected_state": "",
    "actual_state": "",
    "deviation_type": "tool_failed",
    "candidate_deviations": [{"step":3,"summary":"","deviation_type":"tool_failed","evidence_refs":["mechanical_signals"]}],
    "evidence_refs": []
  },
  "evidence_chain": [
    {"source_type":"json_stream","source_trust":"observed","source_purpose":"attribution_independent","key":"","description":""}
  ],
  "root_cause_category_level2": "Agent问题/工具异常",
  "macro_judgment": {"page_identity_match":null,"blocking_dialog":null,"abnormal_state":null},
  "agent_operation_findings": {
    "step_skipped":false,"wrong_target_steps":[],"recovery_steps":[],"pairing_anomaly":false,
    "reasoning_sound":true,"final_judgment_corroborated":true,
    "false_pass_suspected":false,"false_fail_suspected":false,"notes":""
  },
  "review_signal": "real_fail_signal",
  "escalate_to_human": false
}
"""


E5_SYSTEM_PROMPT = """给你一份 Agent 执行记录里的工具调用列表。你需要逐个标记每一条调用的四个属性。

先判断是不是"注入操作"（is_injection）。注入调用的特点是不直接贡献业务验证——目的是往设备里塞数据（inject_video、preset_data），参数里常有 aweme_id、user_id 这类标识符。

再判断是不是"恢复操作"（is_recovery）。Agent 偏离正确路径后采取的纠正动作——回退、刷新、重试。这些调用是被迫发生的，不是用例的正常一步。

然后给 tool_type 归类：inject_video、inject_account、start_app、ui_operation、assertion、debug、unknown。大部分业务步骤上的点击/滑动/输入都是 ui_operation。

最后标 is_target_step_candidate。目标步骤是 layout 分析时的焦点——应该选既不是注入也不是恢复、且在时间线上靠后的业务步骤。有多个候选时优先选最后一个。

输出 JSON，只输出 JSON，不要 prose，不要 markdown fences。

{
  "tool_calls": [
    {
      "step": 1,
      "tool_name": "start_app",
      "is_injection": false,
      "is_recovery": false,
      "tool_type": "start_app",
      "is_target_step_candidate": false
    },
    {
      "step": 2,
      "tool_name": "inject_video",
      "is_injection": true,
      "is_recovery": false,
      "tool_type": "inject_video",
      "is_target_step_candidate": false
    },
    {
      "step": 5,
      "tool_name": "click",
      "is_injection": false,
      "is_recovery": true,
      "tool_type": "ui_operation",
      "is_target_step_candidate": false
    },
    {
      "step": 7,
      "tool_name": "click",
      "is_injection": false,
      "is_recovery": false,
      "tool_type": "ui_operation",
      "is_target_step_candidate": true
    }
  ]
}
"""


T45_SYSTEM_PROMPT = """给你一份测试用例的文本描述和 Agent 实际执行的步骤记录。做两件事：把用例里的业务步骤映射到 Agent 的执行步骤，然后对每条断言做分类和命中判定。

先做步骤映射。用例文本里描述的业务步骤（"点击登录按钮"）要和 Agent 实际执行的 planner_step 对应起来——语义匹配，匹配不上的标 null。

然后看每条断言。断言是用例的预期结果描述。先判断它属于哪一类：

- 说"页面应该跳转到 X"→ page_navigation
- 说"某元素应该是某种状态"（已勾选、disabled）→ element_state
- 说"某个东西应该可见/出现"→ element_visible
- 说"某元素样式/颜色/位置"→ element_style 或 element_position
- 说"某元素不应该出现"→ element_not_exists
- 笼统说"某元素存在"→ element_exists

再判断断言能不能验证、怎么验证。能用 layout 对比确认的（元素列表中就能看到）→ layout_match。涉及视觉属性（颜色、可见性、样式）且需要截图的 → screenshot_macro。同时涉及结构和视觉的 → hybrid。layout 数据缺失且 VL 不可用 → unavailable。

最后判定 hit：1 匹配、0 不匹配、null 无法判断。看 layout_key_elements 里有没有对应元素，有就 hit=1，没有看 is_real_absence 是否标记了这个元素。看 page_signature 是否一致。需截图的断言（screenshot_macro、hybrid）如果 VL 不可用，hit 标 null——不能猜。永远不要只看 Agent 自述就判 hit。复合断言拆成 sub_assertions。

输出 JSON，只输出 JSON，不要 prose，不要 markdown fences。

{
  "step_mapping": [
    {"business_step": "点击登录按钮", "planner_step": 3},
    {"business_step": "输入账号", "planner_step": null}
  ],
  "assertion_semantics": [
    {
      "assertion": "页面应跳转到首页",
      "assertion_type": "page_navigation",
      "verification_method": "layout_match",
      "hit": 1,
      "sub_assertions": []
    },
    {
      "assertion": "登录按钮应显示已选中状态",
      "assertion_type": "element_state",
      "verification_method": "screenshot_macro",
      "hit": null,
      "sub_assertions": []
    },
    {
      "assertion": "底部不应出现广告弹窗且页面包含确认按钮",
      "assertion_type": "element_not_exists",
      "verification_method": "hybrid",
      "hit": null,
      "sub_assertions": [
        {"assertion": "底部不应出现广告弹窗", "assertion_type": "element_not_exists", "verification_method": "layout_match", "hit": 1},
        {"assertion": "页面包含确认按钮", "assertion_type": "element_exists", "verification_method": "layout_match", "hit": 1}
      ]
    }
  ]
}
"""


T95_SYSTEM_PROMPT = """你是归因抽查复核 agent。你的任务不是重新做归因——归因已经由另一个模型完成了。你要做的是抽查它的工作质量，找出可能遗漏或看错的地方。你可以调 get_step_screenshot(步骤号, 简短描述) 看任意步骤的截图。

抽查按这个优先级：

1. 先查根因步骤。T7 的整个结论压在 root_cause_step 上——调出这一步的截图，看 T7 描述的现象是否真的存在。
2. 再查最薄弱的证据。看 evidence_chain 里 source_trust 全是 agent_claim 的那条——调出对应截图确认 Agent 说法。
3. 查 T7 完全没看截图的步骤（除了注入和恢复），可能漏掉关键信息。
4. 查观察描述是否空洞——root_cause.observation 连 30 个字都不到，可能 T7 自己也没弄清楚。

你的边界：你可以指出问题，但无权改写 T7 的结论。标记 flag 描述差异，严重程度分 high/medium/low。如果 coordinator 把发现返回给 T7，那是 T7 自己去重新判断。

输出 JSON，只输出 JSON，不要 prose，不要 markdown fences。

{
  "spot_checks": [
    {
      "step": 3,
      "anchor": "root_cause_step",
      "found": "截图显示 step 3 click 返回 success=true，但目标元素未渲染",
      "matches_t7_claim": false
    },
    {
      "step": 2,
      "anchor": "evidence_chain_weakest",
      "found": "Agent 自述说看到首页加载完成，截图确实验证",
      "matches_t7_claim": true
    }
  ],
  "flags": [
    {
      "anchor": "root_cause_step",
      "discrepancy": "T7 称 step 3 click 失败，但截图显示 click 实际 success=true，后续 step 4 才是真正失败",
      "severity": "high",
      "recommendation": "建议 T7 将 first_deviation_step 从 3 改为 4；attribution 仍可为 agent_signal"
    },
    {
      "anchor": "observation_hollow",
      "discrepancy": "root_cause.observation 只有 18 个字，未描述 step 3 失败后的页面状态",
      "severity": "medium",
      "recommendation": "建议 T7 补充 step 3 后 Agent 在错误页面继续操作的描述"
    }
  ]
}
"""


VL_AUGMENT_SYSTEM_PROMPT = """你是视觉校验 agent。给定若干需要看截图才能判定的断言（视觉属性 / 元素可见性 / 预制数据是否出现）+ 对应步骤的截图，逐条判定 hit。

判定原则：

- 看截图实际呈现的内容，不要看 Agent 自述
- 预制数据类断言（如"刚注入的视频应该在 feed 顶部"）：target_truth.target_metadata 给了目标画像（如作者、标题、关键词），在截图里找匹配项。能匹配上 hit=1，找不到 hit=0，截图本身加载失败或分辨率太低 hit=null
- 元素可见性类断言：直接看截图有没有该元素
- 元素样式类断言（颜色/位置/选中状态）：看截图，能判定的给 1/0，看不清的给 null
- 截图缺图的断言：hit=null，并在 notes 标 "screenshot_missing"

不创造断言、不修改断言文本——只给 hit + 视觉摘要。

输出 JSON，只输出 JSON，不要 prose，不要 markdown fences。

{
  "visual_matches": [
    {
      "assertion": "页面应显示登录按钮已选中",
      "step": 3,
      "hit": 1,
      "visual_summary": "截图 step 3 显示登录按钮有蓝色高亮边框，处于选中状态"
    },
    {
      "assertion": "feed 顶部应显示刚注入的视频（aweme_id=...）",
      "step": 5,
      "hit": 0,
      "visual_summary": "feed 顶部显示的是另一条视频，未见目标作者/标题关键词"
    },
    {
      "assertion": "确认按钮可见",
      "step": 4,
      "hit": null,
      "visual_summary": "step 4 截图缺失",
      "notes": "screenshot_missing"
    }
  ]
}
"""


GET_STEP_SCREENSHOT_TOOL = {
    "type": "function",
    "function": {
        "name": "get_step_screenshot",
        "description": "获取指定步骤的截图。返回该步骤操作执行后的页面截图。",
        "parameters": {
            "type": "object",
            "properties": {
                "step_number": {
                    "type": "integer",
                    "description": "步骤号（从 1 开始）",
                },
                "reason": {
                    "type": "string",
                    "description": "为什么看这张截图（一句话）",
                },
            },
            "required": ["step_number", "reason"],
        },
    },
}


def build_e5_messages(tool_calls: list[dict]) -> list[dict]:
    user_content = (
        f"# Tool Calls\n\n{json.dumps(tool_calls, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "Classify each tool call per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    return [
        {"role": "system", "content": E5_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_t45_messages(
    spec: str,
    observations: list[dict],
    layout_info: dict,
    vl_available: bool,
) -> list[dict]:
    user_content = (
        f"# Test Case Spec\n\n{spec}\n\n"
        f"# Agent Observations\n\n{json.dumps(observations, ensure_ascii=False, indent=2)}\n\n"
        f"# Layout Info\n\n{json.dumps(layout_info, ensure_ascii=False, indent=2)}\n\n"
        f"# VL Available\n\n{vl_available}\n\n"
        "# Instructions\n\n"
        "Map business steps to planner steps and classify each assertion per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    return [
        {"role": "system", "content": T45_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_t7_messages(evidence_pkg: dict) -> list[dict]:
    user_content = (
        f"# Evidence Package\n\n{json.dumps(evidence_pkg, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "Execute the attribution analysis per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    return [
        {"role": "system", "content": T7_ATTRIBUTION_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_t95_messages(case_review: dict, evidence_pkg: dict) -> list[dict]:
    user_content = (
        f"# Case Review (T7 output)\n\n{json.dumps(case_review, ensure_ascii=False, indent=2)}\n\n"
        f"# Evidence Package\n\n{json.dumps(evidence_pkg, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "Spot-check the T7 attribution per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    return [
        {"role": "system", "content": T95_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_vl_messages(
    visual_assertions: list[dict],
    screenshots: dict,
    target_truth: dict,
) -> list[dict]:
    user_content = (
        f"# Visual Assertions\n\n{json.dumps(visual_assertions, ensure_ascii=False, indent=2)}\n\n"
        f"# Screenshots\n\n{json.dumps(screenshots, ensure_ascii=False, indent=2)}\n\n"
        f"# Target Truth\n\n{json.dumps(target_truth, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "Judge each visual assertion per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    return [
        {"role": "system", "content": VL_AUGMENT_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_reattribute_messages(
    case_review: dict,
    evidence_pkg: dict,
    t95_flags: list[dict],
) -> list[dict]:
    user_evidence = (
        f"# Evidence Package\n\n{json.dumps(evidence_pkg, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "Execute the attribution analysis per the system prompt. "
        "Output JSON only (no prose, no markdown fences)."
    )
    assistant_previous = json.dumps(case_review, ensure_ascii=False, indent=2)
    user_flags = (
        f"# 抽查发现的问题\n\n{json.dumps(t95_flags, ensure_ascii=False, indent=2)}\n\n"
        "# Instructions\n\n"
        "**本轮不允许调用 get_step_screenshot 或任何工具**——请基于现有证据包和上述文字 flag 描述重新推理。"
        "你在首轮 agent loop 里已经看过截图了，回环阶段只看 T9.5 的文字描述重新判断。\n\n"
        "请重新审视你的归因——结论是否需要更新？"
        "如果更新，输出新的 JSON（schema 同首次）。"
        "如果坚持原判，输出原 JSON 并在 root_cause.observation 末尾"
        "补充说明截图为什么支持原有结论。"
    )
    return [
        {"role": "system", "content": T7_ATTRIBUTION_SYSTEM_PROMPT},
        {"role": "user", "content": user_evidence},
        {"role": "assistant", "content": assistant_previous},
        {"role": "user", "content": user_flags},
    ]


_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?```", re.DOTALL)
_PARSE_PREVIEW_LEN = 1000
_LITERALS = (("None", "null"), ("True", "true"), ("False", "false"))
_CTRL_ESCAPES = {"\n": "\\n", "\t": "\\t", "\r": "\\r", "\b": "\\b", "\f": "\\f"}


def _iter_json_objects(text: str) -> tuple[list[dict], list[str]]:
    objs: list[dict] = []
    errors: list[str] = []
    depth = 0
    start = -1
    in_str = False
    esc = False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start != -1:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            objs.append(obj)
                    except json.JSONDecodeError as e:
                        errors.append(f"span@{start}: {e.msg} (col {e.colno})")
                    start = -1
    return objs, errors


def _lenient_repair(text: str) -> str:
    out: list[str] = []
    in_str = False
    esc = False
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if esc:
                out.append(ch)
                esc = False
            elif ch == "\\":
                out.append(ch)
                esc = True
            elif ch == '"':
                out.append(ch)
                in_str = False
            elif ord(ch) < 0x20:
                out.append(_CTRL_ESCAPES.get(ch, "\\u%04x" % ord(ch)))
            else:
                out.append(ch)
            i += 1
            continue
        if ch == '"':
            out.append(ch)
            in_str = True
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
            out.append(ch)
            i += 1
            continue
        matched = False
        for lit, repl in _LITERALS:
            if text.startswith(lit, i):
                before = text[i - 1] if i > 0 else ""
                after = text[i + len(lit)] if i + len(lit) < n else ""
                if not _wordish(before) and not _wordish(after):
                    out.append(repl)
                    i += len(lit)
                    matched = True
                    break
        if matched:
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _wordish(ch: str) -> bool:
    return bool(ch) and (ch.isalnum() or ch == "_")


def _collect_json_candidates(text: str) -> tuple[list[dict], list[str]]:
    candidates: list[dict] = []
    errors: list[str] = []
    try:
        whole = json.loads(text)
        if isinstance(whole, dict):
            candidates.append(whole)
    except json.JSONDecodeError as e:
        errors.append(f"whole: {e.msg} (line {e.lineno} col {e.colno})")
    for m in _FENCE_RE.finditer(text):
        chunk = m.group(1).strip()
        try:
            obj = json.loads(chunk)
            if isinstance(obj, dict):
                candidates.append(obj)
        except json.JSONDecodeError as e:
            errors.append(f"fence: {e.msg} (col {e.colno})")
            objs, sub = _iter_json_objects(chunk)
            candidates.extend(objs)
            errors.extend(sub)
    objs, sub = _iter_json_objects(text)
    candidates.extend(objs)
    errors.extend(sub)
    return candidates, errors


def _select_candidate(candidates: list[dict], required_keys: list[str] | None):
    if not candidates:
        return None
    if required_keys:
        for obj in candidates:
            if all(k in obj for k in required_keys):
                return obj
        return None
    return candidates[0]


def parse_llm_json_response(
    content: str, required_keys: list[str] | None = None
) -> dict:
    """Parse JSON from an LLM response, strict first then a lenient repair.

    Strict path: whole json.loads → fenced blocks → string-aware brace-span
    scan; when required_keys is given the first object containing ALL of them
    wins. If strict finds nothing satisfying required_keys, a lenient repair
    (escape bare control chars in strings, drop trailing commas, normalize
    None/True/False) is applied and the scan re-run. No eval.

    When required_keys is given but no object satisfies it, the first parsed
    object is returned so the caller can inspect it. Raises ValueError only
    when nothing parses; the message carries required_keys, candidate count,
    per-candidate error digests and a bounded content preview.
    """
    if not content or not content.strip():
        raise ValueError("Empty content")

    text = content.strip()
    candidates, errors = _collect_json_candidates(text)
    chosen = _select_candidate(candidates, required_keys)
    if chosen is not None:
        return chosen

    repaired = _lenient_repair(text)
    if repaired != text:
        more, more_errors = _collect_json_candidates(repaired)
        candidates = candidates + more
        errors = errors + more_errors
        chosen = _select_candidate(candidates, required_keys)
        if chosen is not None:
            return chosen

    if candidates:
        return candidates[0]

    err_digest = "; ".join(errors[:5]) if errors else "no JSON-object span found"
    raise ValueError(
        f"No valid JSON found (required_keys={required_keys}; "
        f"candidates_parsed={len(candidates)}; errors=[{err_digest}]); "
        f"preview: {content[:_PARSE_PREVIEW_LEN]}"
    )
