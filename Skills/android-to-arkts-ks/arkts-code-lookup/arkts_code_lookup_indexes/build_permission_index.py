#!/usr/bin/env python3
"""
build_permission_index.py

Regenerate PERMISSION_INDEX.md from the authoritative permissions_list/ source files.

Source → Type mapping:
  开放权限（系统授权）.md  → A  (system_grant,     normal,     open)
  开放权限（用户授权）.md  → B  (user_grant,        normal,     open)
  受限开放权限.md          → C  (system_grant,     restricted)
                           → D  (user_grant,        restricted)
                           → E  (manual_settings,   restricted)
  企业类应用可用权限.md    → F  (enterprise_normal)
  仅MDM应用可用权限.md     → F  (enterprise_mdm)

Usage:
    python build_permission_index.py [--dry-run]

Options:
    --dry-run   Print the generated content to stdout without writing the file.
"""

import re
import sys
from pathlib import Path
from dataclasses import dataclass, field

BASE_DIR = Path(__file__).parent
OUTPUT   = BASE_DIR / "PERMISSION_INDEX.md"
PERM_DIR = BASE_DIR.parent / "arkts_code_lookup_references" / "app-permissions" / "permissions_list"

# ── Source files ──────────────────────────────────────────────────────────────
SRC_A     = PERM_DIR / "开放权限（系统授权）.md"
SRC_B     = PERM_DIR / "开放权限（用户授权）.md"
SRC_CDE   = PERM_DIR / "受限开放权限.md"
SRC_F_ENT = PERM_DIR / "企业类应用可用权限.md"
SRC_F_MDM = PERM_DIR / "仅MDM应用可用权限.md"

# Permissions that support "allow this time only" (单次授权)
SINGLE_AUTH_PERMS = {
    "ohos.permission.APPROXIMATELY_LOCATION",
    "ohos.permission.LOCATION",
    "ohos.permission.LOCATION_IN_BACKGROUND",
    "ohos.permission.READ_PASTEBOARD",
}

# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class Permission:
    name: str
    desc: str        = ""   # First description sentence (cleaned)
    level: str       = ""   # normal / system_basic / system_core / enterprise_normal / enterprise_mdm
    auth: str        = ""   # system_grant / user_grant / manual_settings
    version: str     = ""   # Raw version string, e.g. "8" or "12（API 16起面向普通应用）"
    device: str      = ""   # 支持设备 value (optional)
    scene: str       = ""   # First special-scene sentence (optional)
    change_info: str = ""   # 变更信息 value (optional)

# ── Regex helpers ─────────────────────────────────────────────────────────────

# Matches permission headings at any heading level:  #### ohos.permission.NAME
RE_PERM = re.compile(r'^#{1,6}\s+(ohos\.permission\.[A-Za-z0-9_.]+)\s*$')
# Any Markdown heading line
RE_HEADING = re.compile(r'^#{1,6}\s+')

# Field patterns: handle both **field**：value and field**：value (asymmetric bold)
def _field_re(label: str) -> re.Pattern:
    return re.compile(rf'\*?\*?{re.escape(label)}\*?\*?\s*[：:]\s*(.+)')

RE_LEVEL   = _field_re("权限级别")
RE_AUTH    = _field_re("授权方式")
RE_VERSION = _field_re("起始版本")
RE_DEVICE  = _field_re("支持设备")
RE_CHANGE  = _field_re("变更信息")

# Marks start of the special-scene block
RE_SCENE_HDR = re.compile(r'可申请此权限的特殊场景')

# Lines to skip when looking for the description sentence
_DESC_SKIP = re.compile(
    r'^\s*$'           # blank
    r'|^\s*\*\*'       # bold field
    r'|^\s*!\['        # image
    r'|^\s*[-*+>]'     # list / blockquote
    r'|^\s*#+\s'       # heading
    r'|^\s*\|'         # table
    r'|^\s*```'        # code fence
)

# ── Parsers ───────────────────────────────────────────────────────────────────

def _clean(raw: str) -> str:
    """Strip bold markers, Markdown links, trailing punctuation from a field value."""
    s = raw.strip().rstrip('*').strip()
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)   # [text](url) → text
    return s.rstrip('。.').strip()


def _extract_desc(block: list[str]) -> str:
    """Return the first meaningful description sentence from a permission block."""
    for line in block:
        if _DESC_SKIP.match(line):
            continue
        text = line.strip()
        # Remove inline images and links
        text = re.sub(r'!\[[^\]]*\]\([^)]+\)', '', text)
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
        text = re.sub(r'\*+', '', text).strip()
        if not text:
            continue
        # Take first sentence
        sentence = re.split(r'[。！？\n]', text)[0].strip()
        if not sentence:
            continue
        # Strip "允许应用" / "允许" opener
        sentence = re.sub(r'^允许应用\s*', '', sentence)
        sentence = re.sub(r'^允许\s*', '', sentence)
        return sentence.strip()
    return ""


def _extract_scene(block: list[str]) -> str:
    """
    Return the first non-trivial sentence from the 特殊场景与功能 section.

    Handles two formats:
      A) Marker and content on the SAME line:
           **可申请此权限的特殊场景与功能：** 当前仅PC/2in1设备应用可申请此权限。
      B) Marker on its own line, content on subsequent lines:
           **可申请此权限的特殊场景与功能：**
           (blank)
              - 证券登录或交易：...
    """
    in_scene = False
    for line in block:
        stripped = line.strip()
        if RE_SCENE_HDR.search(stripped):
            in_scene = True
            # Case A: content on the same line after the marker
            after = re.sub(r'.*可申请此权限的特殊场景与功能[：:][^*]*\*?\*?\s*', '', stripped).strip()
            after = re.sub(r'\*+', '', after).strip()
            if after:
                sentence = re.split(r'[。！？\n]', after)[0].strip()
                sentence = re.sub(r'^当前仅', '仅', sentence)
                if sentence:
                    return sentence
            continue
        if not in_scene:
            continue
        # Stop at next bold field (but not the scene header itself)
        if stripped.startswith('**') and not RE_SCENE_HDR.search(stripped):
            break
        if stripped.startswith('![') or not stripped:
            continue
        # Remove list markers
        text = re.sub(r'^[-*+]\s*', '', stripped)
        text = re.sub(r'^\d+\.\s*', '', text)
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
        text = re.sub(r'\*+', '', text).strip()
        if not text:
            continue
        sentence = re.split(r'[。！？\n]', text)[0].strip()
        sentence = re.sub(r'^应用需要\s*', '', sentence)
        sentence = re.sub(r'^应用\s*', '', sentence)
        if sentence:
            return sentence
    return ""


def parse_file(path: Path) -> list[Permission]:
    """Parse all ohos.permission.* entries from a permissions_list markdown file."""
    lines = path.read_text(encoding='utf-8').splitlines()
    permissions: list[Permission] = []
    i = 0
    while i < len(lines):
        m = RE_PERM.match(lines[i])
        if not m:
            i += 1
            continue
        name = m.group(1)
        # Collect body lines until the next heading
        block: list[str] = []
        i += 1
        while i < len(lines) and not RE_HEADING.match(lines[i]):
            block.append(lines[i])
            i += 1

        perm = Permission(name=name)
        perm.desc  = _extract_desc(block)
        perm.scene = _extract_scene(block)

        body = '\n'.join(block)
        m2 = RE_LEVEL.search(body)
        if m2:
            perm.level = _clean(m2.group(1))
        m2 = RE_AUTH.search(body)
        if m2:
            raw = _clean(m2.group(1))
            if '手动设置' in raw:
                perm.auth = 'manual_settings'
            elif '用户授权' in raw:
                perm.auth = 'user_grant'
            else:
                perm.auth = 'system_grant'
        m2 = RE_VERSION.search(body)
        if m2:
            perm.version = _clean(m2.group(1))
        m2 = RE_DEVICE.search(body)
        if m2:
            perm.device = _clean(m2.group(1))
        m2 = RE_CHANGE.search(body)
        if m2:
            perm.change_info = _clean(m2.group(1))

        permissions.append(perm)

    return permissions

# ── Column value helpers ──────────────────────────────────────────────────────

def _esc_pipe(s: str) -> str:
    """Escape pipe characters for use inside Markdown table cells."""
    return s.replace('|', r'\|')


def _b_note(p: Permission) -> str:
    """Determine the B-class "特殊说明" column value."""
    notes: list[str] = []
    if p.name == 'ohos.permission.LOCATION':
        notes.append('必须同时申请 APPROXIMATELY_LOCATION')
    if p.name == 'ohos.permission.LOCATION_IN_BACKGROUND':
        return '**特殊流程**（见下文）'
    if p.name in SINGLE_AUTH_PERMS:
        notes.append('支持单次授权')
    if p.name == 'ohos.permission.APP_TRACKING_CONSENT':
        return '弹窗取决于系统"跨应用关联"开关'
    if p.device:
        notes.append(_esc_pipe(p.device))
    return '；'.join(notes) if notes else '—'


def _d_restriction(p: Permission) -> str:
    """Determine the D-class "特殊场景限制" column value."""
    if p.name in ('ohos.permission.READ_WRITE_DOWNLOAD_DIRECTORY',
                   'ohos.permission.READ_WRITE_DOCUMENTS_DIRECTORY'):
        return '级别已变normal，但当前仍需ACL'
    # READ_PASTEBOARD: the scene section is complex; the key restriction is the
    # use-case list (the PC/2in1 note is about a different authorization flow)
    if p.name == 'ohos.permission.READ_PASTEBOARD':
        return '银行/口令/文档编辑/输入法/开源框架'
    if p.scene:
        s = p.scene
        if re.search(r'克隆|备份|同步', s):
            return '仅克隆/备份/同步场景'
        if re.search(r'仅.*PC|仅.*2in1|PC.*设备', s):
            return '仅PC/2in1设备'
        # Return condensed first clause
        short = re.split(r'[：:，,]', s)[0].strip()
        return short if short else s
    if p.device and re.search(r'PC|2in1', p.device):
        return f'仅{_esc_pipe(p.device)}设备'
    if p.change_info and 'normal' in p.change_info:
        return '级别已变normal，但当前仍需ACL'
    return '—'


def _e_device(p: Permission) -> str:
    return _esc_pipe(p.device) if p.device else '—'


def _e_scene(p: Permission) -> str:
    return p.scene if p.scene else '—'

# ── Table row formatters ──────────────────────────────────────────────────────

def row_A(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {p.version} |'

def row_B(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {p.version} | {_b_note(p)} |'

def row_C(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {p.level} | {p.version} |'

def row_D(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {_d_restriction(p)} | {p.version} |'

def row_E(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {_e_device(p)} | {_e_scene(p)} | {p.version} |'

def row_F(p: Permission) -> str:
    return f'| `{p.name}` | {p.desc} | {p.version} |'

# ── Static text blocks ────────────────────────────────────────────────────────

_HEADER = """\
# 权限类型速查索引

> 用于代码生成时快速判断权限类型，选择对应的处理流程

---

## 处理流程总览

| 权限类型 | 授权方式 | 所需步骤 |
|---------|---------|---------|
| **A. 普通开放 - 系统授权** | system_grant | 声明权限 → 访问接口 |
| **B. 普通开放 - 用户授权** | user_grant | 声明权限 → 运行时弹窗申请 → 访问接口 |
| **C. 受限 - 系统授权** | system_grant | AGC审批 → 声明权限（ACL方式） → 访问接口 |
| **D. 受限 - 用户授权** | user_grant | AGC审批 → 声明权限（ACL方式） → 运行时弹窗申请 → 访问接口 |
| **E. 受限 - 手动设置授权** | manual_settings | AGC审批 → 声明权限（ACL方式） → openPermissionOnSetting引导 |
| **F. 企业/MDM专用** | system_grant | 仅企业/MDM应用可用，需手动签名，声明权限 |

---"""

_FOOTER = """\
---

## 特殊处理说明

### 后台位置权限（LOCATION_IN_BACKGROUND）- 特殊流程

申请 `ohos.permission.LOCATION_IN_BACKGROUND` 需要特殊的**分步申请流程**：

1. 先申请前台位置权限（二选一）：
   - 仅模糊位置：`APPROXIMATELY_LOCATION`
   - 精确位置：`APPROXIMATELY_LOCATION` + `LOCATION`
2. 调用 `requestPermissionsFromUser()` 申请前台位置权限，用户点击允许
3. 再调用 `requestPermissionOnSetting()` 拉起权限设置弹窗，引导用户授权后台位置
4. 用户在弹窗中授予后台位置权限

> **备选方案**：可通过申请 LOCATION 类型长时任务 + 前台位置权限替代后台位置权限，无需申请 `LOCATION_IN_BACKGROUND`。

---

### 支持单次授权的权限

以下权限弹窗中包含"**允许本次使用**"选项（基于最小化授权原则）：

| 权限名 | 说明 |
|-------|------|
| `ohos.permission.READ_PASTEBOARD` | 读取剪贴板（受限，D类） |
| `ohos.permission.APPROXIMATELY_LOCATION` | 模糊位置 |
| `ohos.permission.LOCATION` | 精确位置 |
| `ohos.permission.LOCATION_IN_BACKGROUND` | 后台位置 |

**单次授权规则**：
- 应用在前台时保持有效
- 切至后台后 10 秒开始计时，到时取消授权
- 卡片可见或设置了定位类长时任务时，计时暂停
"""

# ── Generator ─────────────────────────────────────────────────────────────────

def generate(dry_run: bool = False) -> None:
    # ── Load and classify permissions ─────────────────────────────────────────
    perms_A = parse_file(SRC_A)
    perms_B = parse_file(SRC_B)

    restricted = parse_file(SRC_CDE)
    perms_C = [p for p in restricted if p.auth == 'system_grant']
    perms_D = [p for p in restricted if p.auth == 'user_grant']
    perms_E = [p for p in restricted if p.auth == 'manual_settings']

    perms_F_ent = parse_file(SRC_F_ENT)
    perms_F_mdm = parse_file(SRC_F_MDM)

    print(f"Parsed: A={len(perms_A)}  B={len(perms_B)}  "
          f"C={len(perms_C)}  D={len(perms_D)}  E={len(perms_E)}  "
          f"F(ent)={len(perms_F_ent)}  F(mdm)={len(perms_F_mdm)}")

    # ── Build output ──────────────────────────────────────────────────────────
    out: list[str] = [_HEADER]

    # ── A ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## A 类：普通开放权限 - 系统授权（system_grant）",
        "",
        "**处理方式**：仅在 `module.json5` 中声明，系统安装时自动授权，无需运行时弹窗。",
        "",
        "> 参考文档：`app-permissions/requesting_permission/声明权限.md`",
        "",
        "| 权限名 | 用途 | 起始版本 |",
        "|-------|------|---------|",
        *[row_A(p) for p in perms_A],
        "",
        "---",
    ]

    # ── B ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## B 类：普通开放权限 - 用户授权（user_grant）",
        "",
        "**处理方式**：声明权限 + 调用 `requestPermissionsFromUser()` 运行时弹窗。",
        "若用户首次拒绝后，调用 `requestPermissionOnSetting()` 引导到设置（需 API ≥ 12）。",
        "",
        "> 参考文档：`app-permissions/requesting_permission/声明权限.md`"
        " + `向用户申请授权.md` + `再次向用户申请授权.md`",
        "",
        "| 权限名 | 用途 | 起始版本 | 特殊说明 |",
        "|-------|------|---------|---------|",
        *[row_B(p) for p in perms_B],
        "",
        "> **注意**：`READ_WRITE_DOWNLOAD_DIRECTORY`（v11）和 `READ_WRITE_DOCUMENTS_DIRECTORY`"
        "（v11）虽已变更为 normal 级别，但当前版本仍需采用**受限权限申请方式**（ACL），处理参考 D 类流程。",
        "",
        "---",
    ]

    # ── C ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## C 类：受限开放权限 - 系统授权（restricted + system_grant）",
        "",
        "**处理方式**：",
        "1. 向 AGC（AppGallery Connect）提交申请并获取 Profile，将受限权限添加到 ACL",
        "2. 在 `module.json5` 中声明权限（使用 ACL 方式）",
        "3. 无需运行时弹窗，系统自动授权",
        "",
        "> 参考文档：`app-permissions/requesting_permission/申请受限权限.md`",
        "",
        "| 权限名 | 用途 | 级别 | 起始版本 |",
        "|-------|------|------|---------|",
        *[row_C(p) for p in perms_C],
        "",
        "---",
    ]

    # ── D ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## D 类：受限开放权限 - 用户授权（restricted + user_grant）",
        "",
        "**处理方式**：",
        "1. 向 AGC 提交申请并获取 Profile，将受限权限添加到 ACL",
        "2. 在 `module.json5` 中声明权限（ACL 方式，需填写 `reason` 和 `usedScene`）",
        "3. 运行时调用 `requestPermissionsFromUser()` 弹窗申请",
        "4. 若被拒绝，调用 `requestPermissionOnSetting()` 引导到设置（需 API ≥ 12）",
        "",
        "> 参考文档：`app-permissions/requesting_permission/申请受限权限.md` + `向用户申请授权.md`",
        "",
        "| 权限名 | 用途 | 特殊场景限制 | 起始版本 |",
        "|-------|------|------------|---------|",
        *[row_D(p) for p in perms_D],
        "",
        "---",
    ]

    # ── E ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## E 类：受限开放权限 - 手动设置授权（restricted + manual_settings）",
        "",
        "**处理方式**：",
        "1. 向 AGC 提交申请并获取 Profile，将受限权限添加到 ACL",
        "2. 在 `module.json5` 中声明权限（ACL 方式）",
        "3. 运行时检查权限状态，若未授权则调用 `openPermissionOnSetting()` 引导到系统设置手动开启",
        "",
        "> 参考文档：`app-permissions/requesting_permission/手动设置授权.md` + `申请受限权限.md`",
        "",
        "| 权限名 | 用途 | 支持设备 | 特殊场景 | 起始版本 |",
        "|-------|------|---------|---------|---------|",
        *[row_E(p) for p in perms_E],
        "",
        "---",
    ]

    # ── F ──────────────────────────────────────────────────────────────────
    out += [
        "",
        "## F 类：企业/MDM 专用权限",
        "",
        "**处理方式**：",
        "- 这些权限**仅限企业定制设备**，不上架华为应用市场",
        "- **不支持自动签名**，需手动签名（在 AGC 获取企业 Profile）",
        "- 在 `module.json5` 中声明权限（ACL 方式）",
        "- 授权方式均为 `system_grant`，无需运行时弹窗",
        "",
        "> 参考文档：`app-permissions/permissions_list/企业类应用可用权限.md`"
        " + `仅MDM应用可用权限.md`",
        "",
        "**企业普通应用（enterprise_normal）可用权限：**",
        "",
        "| 权限名 | 用途 | 起始版本 |",
        "|-------|------|---------|",
        *[row_F(p) for p in perms_F_ent],
        "",
        "**仅MDM应用（enterprise_mdm）可用权限：**",
        "",
        "| 权限名 | 用途 | 起始版本 |",
        "|-------|------|---------|",
        *[row_F(p) for p in perms_F_mdm],
    ]

    out += ["", _FOOTER]

    content = '\n'.join(out)

    if dry_run:
        print(content)
        print(f"\n[DRY RUN] {len(content):,} chars, {len(out)} lines — would write to {OUTPUT}")
    else:
        OUTPUT.write_text(content, encoding='utf-8')
        old_size = OUTPUT.stat().st_size if OUTPUT.exists() else 0
        print(f"Wrote {OUTPUT}  ({len(content):,} chars)")

# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(
        description="Regenerate PERMISSION_INDEX.md from permissions_list/ source files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--dry-run", action="store_true",
                    help="Print generated content to stdout without writing")
    args = ap.parse_args()
    generate(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
