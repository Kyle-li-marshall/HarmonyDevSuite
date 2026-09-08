"""vocabulary.py — Centralized vocabulary constants.

Product-bound and shared vocabulary for the reviewer. Consolidated here so
that adapting to a different tested App only requires editing this one file.

Categories:
- RECOVERY_KEYWORDS / RECOVERY_TOOLS: shared by assertion_parser + event_stream_parser
- PRODUCT_CHANNEL_KEYWORDS: product-specific channel words (bound to tested App)
- PAGE_SIGNATURES: page identity signatures (bound to tested App)

Universal/UI-generic words (ASSERTION_TYPE_PATTERNS, ELEMENT_STATE_ADJACENT_NOUNS,
EXCLUDED_TYPES, EXCLUDED_ID_PREFIXES, KEY_MARKERS) remain in their consuming
modules because they are tightly coupled to the parsing logic or are
HarmonyOS-framework-level rather than product-bound.
"""

from __future__ import annotations


RECOVERY_KEYWORDS: tuple[str, ...] = ("返回", "关闭", "撤销", "回退", "退出")
RECOVERY_TOOLS: tuple[str, ...] = ("go_back", "back", "home", "swipe", "scroll")


PRODUCT_CHANNEL_KEYWORDS: list[str] = ["微信", "QQ", "手机登录", "酷狗"]


# Order matters: more specific signatures checked first to avoid false matches
# (mine_page must be checked before home_page because "听书" appears in both contexts)
PAGE_SIGNATURES: dict[str, dict[str, list[str]]] = {
    "mine_page": {
        "required_any": ["会员中心", "我喜欢", "本地/云盘", "会员畅享"],
    },
    "login_page": {
        "required_any": ["登录"],
        "required_one_of": ["协议", "隐私", "一键登录", "其他登录"],
    },
    "home_page": {
        "required_any": ["推荐", "猜你喜欢", "免费听"],
    },
}
