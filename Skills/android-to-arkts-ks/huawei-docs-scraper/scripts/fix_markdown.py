#!/usr/bin/env python3
"""
fix_markdown.py

Fix common Markdown syntax errors in scraped HarmonyOS API reference docs.

Fixes applied:
  1. Duplicate h1 title — scraper prepends "# Title" + source link, but the
     page HTML also begins with "# Title"; the second occurrence is removed.
  2. Orphaned bold markers — lines containing only "**" (+ whitespace) are removed.
  3. Asymmetric bold markers — lines like "系统能力：** foo" missing their
     opening "**" are corrected to "**系统能力：** foo".
  4. [h2] / [h3] text artifacts inside headings — "#### [h2]method" → "#### method".
  5. Code fences without a language tag — opening "```" with no language identifier
     gets "typescript" appended (configurable via --lang).
  6. Broken list items — a lone "-" on one line with its content on the next line
     is merged: "- " + content.
  7. Trailing whitespace stripped from every line.
  8. Runs of 3+ consecutive blank lines collapsed to 2.
  9. Indented section-header labels — bold-wrapped API section labels like
     "           **参数：**" that have spurious leading whitespace (from HTML
     nesting) are dedented to column 0.
 10. Bold label spacing — a missing space between a bold section label and its
     inline value is inserted: "**起始版本：**5.1.0(18)" → "**起始版本：** 5.1.0(18)".
 11. Redundant CDN image links — lines consisting solely of an empty-alt image
     pointing to contentcenter-vali-drcn.dbankcdn.cn (signed, expiring URLs for
     decorative note/caution icons) are removed entirely.
 12. Asymmetric bold in table cells — a table cell whose content ends with '**'
     but does not start with '**' (odd number of '**' tokens) gets a prepended
     opening marker: "| naviTurnMode（16进制）** |" → "| **naviTurnMode（16进制）** |".
 13. Deprecated sections (opt-in, --remove-deprecated) — headings whose text
     contains '(deprecated)' and all body content until the next heading at the
     same or higher level are removed entirely.
 14. Deprecated table rows (opt-in, --remove-deprecated) — table rows where
     the first column contains 'deprecated' (e.g. "type(deprecated)",
     "DATE_FORMAT(deprecated21)", "numberdeprecated") are removed.

Usage:
    python fix_markdown.py <directory> [--dry-run] [--lang typescript]
                           [--no-remove-deprecated]

Examples:
    # Preview which files would change (no writes):
    python fix_markdown.py ./harmonyos-references --dry-run

    # Fix all files, tag code blocks as 'typescript':
    python fix_markdown.py ./harmonyos-references

    # Fix with ArkTS language tag instead:
    python fix_markdown.py ./harmonyos-references --lang arkts

    # Keep deprecated sections (disabled by default):
    python fix_markdown.py ./harmonyos-references --no-remove-deprecated
"""

import argparse
import re
import sys
from pathlib import Path


# ── Individual fixers ─────────────────────────────────────────────────────────

def fix_duplicate_title(content: str) -> str:
    """
    Remove the second occurrence of the h1 title that appears early in the file.

    The scraper writes:
        # Title
        > 来源: URL
        [page markdown …]

    The page markdown itself often begins with the same "# Title" (from <h1>),
    producing a duplicate within the first ~20 lines.
    We keep the first occurrence and remove the second.
    """
    lines = content.split('\n')

    # Locate the first h1 (exactly one '#' followed by a space and text)
    first_h1_idx = None
    first_h1 = None
    for i, line in enumerate(lines):
        if re.match(r'^# [^#]', line):
            first_h1_idx = i
            first_h1 = line.strip()
            break

    if first_h1_idx is None:
        return content

    # Search for a duplicate within the next 25 lines
    for i in range(first_h1_idx + 1, min(first_h1_idx + 26, len(lines))):
        if lines[i].strip() == first_h1:
            del lines[i]
            return '\n'.join(lines)

    return content


def fix_orphaned_bold_markers(content: str) -> str:
    """Remove lines that consist only of '**' or '***' (optionally surrounded by whitespace)."""
    return '\n'.join(
        line for line in content.split('\n')
        if not re.match(r'^\s*\*{2,3}\s*$', line)
    )


def fix_asymmetric_bold(content: str) -> str:
    """
    Fix lines where a known keyword is followed by '**' but the line does
    not start with '**', i.e. the opening bold marker is missing.

    Two variants are handled:
      Pattern 1 — closing '**' appears AFTER the colon:
        系统能力：** SystemCapability.Foo   →   **系统能力：** SystemCapability.Foo
        起始版本：**4.1.0(11)               →   **起始版本：**4.1.0(11)

      Pattern 2 — closing '**' appears BEFORE the colon:
        需要权限**：ohos.permission.FOO     →   **需要权限**：ohos.permission.FOO
    """
    _KEYWORDS = (
        r'系统能力|卡片能力|元服务API|元服务 API|起始版本'
        r'|模型约束|约束限制|使用说明|以下错误码|接口说明'
        r'|权限列表|需要权限'
    )
    # Pattern 1: keyword[：:]** …  (** after colon, opening ** missing)
    _PAT1 = re.compile(rf'^({_KEYWORDS})[：:]\*\*')
    # Pattern 2: keyword**[：:] …  (** before colon, opening ** missing)
    _PAT2 = re.compile(rf'^({_KEYWORDS})\*\*[：:]')

    result = []
    for line in content.split('\n'):
        stripped = line.lstrip()
        if (_PAT1.match(stripped) or _PAT2.match(stripped)) and not stripped.startswith('**'):
            indent = line[:len(line) - len(stripped)]
            line = indent + '**' + stripped
        result.append(line)
    return '\n'.join(result)


def fix_h_tag_artifacts(content: str) -> str:
    """
    Remove '[h1]' … '[h6]' text artifacts that were left inside Markdown headings
    during HTML→Markdown conversion.

    Example:  "#### [h2]listLanguages"  →  "#### listLanguages"
    """
    return re.sub(r'^(#{1,6}\s*)\[h\d\]\s*', r'\1', content, flags=re.MULTILINE)


def fix_code_block_language(content: str, lang: str = 'typescript') -> str:
    """
    Add a language identifier to opening code fences that have none.
    Closing fences are never modified.

    Example:
        ```                 →   ```typescript
        const x = 1;            const x = 1;
        ```                     ```
    """
    lines = content.split('\n')
    result = []
    inside_fence = False
    fence_re = re.compile(r'^(`{3,})(.*)')

    for line in lines:
        m = fence_re.match(line)
        if m:
            fence, rest = m.group(1), m.group(2).strip()
            if not inside_fence:
                # Opening fence
                if not rest:
                    line = fence + lang
                inside_fence = True
            else:
                # Closing fence — leave unchanged
                inside_fence = False
        result.append(line)

    return '\n'.join(result)


def fix_broken_list_items(content: str) -> str:
    """
    Merge a lone list marker '-' (possibly indented) with the content that
    appears on the next line.

    Before:
            -
        some description here

    After:
            - some description here
    """
    lines = content.split('\n')
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r'^\s*-\s*$', line) and i + 1 < len(lines):
            next_line = lines[i + 1]
            # Only merge when the next line has real content and is not
            # another block-level element (list item, heading, table row, fence…)
            if next_line.strip() and not re.match(r'^\s*[-*+#|`>]', next_line.strip()):
                indent = re.match(r'^(\s*)', line).group(1)
                result.append(f'{indent}- {next_line.strip()}')
                i += 2
                continue
        result.append(line)
        i += 1
    return '\n'.join(result)


def fix_trailing_whitespace(content: str) -> str:
    """Strip trailing whitespace from every line."""
    return '\n'.join(line.rstrip() for line in content.split('\n'))


def fix_excessive_blank_lines(content: str) -> str:
    """Collapse runs of 3+ blank lines to exactly 2 blank lines."""
    return re.sub(r'\n{4,}', '\n\n\n', content)


def fix_version_suffixes(content: str) -> str:
    """
    Remove version-number superscripts that were appended directly to identifiers
    during HTML→Markdown conversion (original HTML used <sup>12+</sup>).

    Affected patterns:
      - Table cells:  "| identifier12+ | string |" → "| identifier | string |"

    Headings (e.g. "#### CaptionsManager8+") are intentionally left unchanged
    because the version suffix is meaningful API metadata in that context.

    The regex `(?<=[a-zA-Z_])\\d{1,3}\\+` matches digits+'+' that are
    immediately preceded by a letter/underscore (no space), which is how
    version suffixes appear when attached to identifiers.

    Table-cell cleaning is restricted to cells whose trimmed content looks like
    a pure identifier (only word characters and dots, no spaces), to avoid
    accidentally mutating version descriptions in prose cells.
    """
    _VER = re.compile(r'(?<=[a-zA-Z_])\d{1,3}\+')
    _IDENT = re.compile(r'^[\w.]+$')

    lines = content.split('\n')
    result = []
    for line in lines:
        if line.startswith('|'):
            # Table rows: only clean cells that are pure identifiers
            parts = line.split('|')
            new_parts = []
            for cell in parts:
                stripped = cell.strip()
                if _IDENT.match(stripped) and _VER.search(stripped):
                    cell = cell.replace(stripped, _VER.sub('', stripped))
                new_parts.append(cell)
            line = '|'.join(new_parts)
        result.append(line)
    return '\n'.join(result)


def fix_table_spacing(content: str) -> str:
    """
    Ensure every table is preceded by a blank line.

    CommonMark requires a blank line between a paragraph and a table.
    The scraper often produces patterns like:

        **参数**：
        | 参数名 | 类型 | 说明 |

    which some parsers refuse to render as a table. This fixer inserts
    a blank line before the first `|` row when the immediately preceding
    non-empty line is not already a table row or a blank line.
    """
    lines = content.split('\n')
    result: list[str] = []
    for line in lines:
        if line.startswith('|') and result:
            prev = result[-1]
            if prev.strip() and not prev.startswith('|'):
                result.append('')
        result.append(line)
    return '\n'.join(result)


def fix_lone_backtick_in_table(content: str) -> str:
    """
    Escape lone backtick characters inside table cells so they don't create
    unclosed inline-code spans.

    A bare  `  in a table cell (e.g. the key description "按键'`'")
    causes the rest of the line to be treated as an open code span.
    We replace every isolated backtick (one not part of a `` ` `` pair or
    a ``` fence) with the escaped form \\`.

    Only lines that:
      - start with '|'  (are table rows), and
      - contain an odd number of UNESCAPED backticks, and
      - are NOT a code-fence line themselves
    are processed.

    Already-escaped backticks (\\`) are never double-escaped, making the
    fixer idempotent.
    """
    # Matches a backtick NOT preceded by a backslash
    _UNESCAPED_BT = re.compile(r'(?<!\\)`')

    lines = content.split('\n')
    result = []
    inside_fence = False

    for line in lines:
        # Track fence state so we never touch lines inside a code block
        if re.match(r'^`{3,}', line):
            inside_fence = not inside_fence

        if not inside_fence and line.startswith('|') and len(_UNESCAPED_BT.findall(line)) % 2 == 1:
            # Escape each lone (un-paired) unescaped backtick.
            # Strategy: walk through the line; when we see a ` not immediately
            # adjacent to another ` and not already preceded by \, escape it.
            new_line = []
            i = 0
            while i < len(line):
                ch = line[i]
                if ch == '`':
                    # Peek ahead for a run of backticks
                    j = i
                    while j < len(line) and line[j] == '`':
                        j += 1
                    run = line[i:j]
                    if len(run) == 1:
                        # Already escaped? (previous char is backslash)
                        if new_line and new_line[-1] == '\\':
                            new_line.append('`')  # leave as-is
                        else:
                            new_line.append('\\`')
                    else:
                        new_line.append(run)
                    i = j
                else:
                    new_line.append(ch)
                    i += 1
            line = ''.join(new_line)

        result.append(line)
    return '\n'.join(result)


def fix_table_cell_asymmetric_bold(content: str) -> str:
    """
    Fix table cells where a closing '**' exists but the opening '**' is missing.

    The HTML→Markdown converter occasionally emits a table header cell whose
    content ends with '**' but has no matching opening marker, e.g.:

        | naviTurnMode（16进制）** | **显示内容参考样式** | **含义** |
        →
        | **naviTurnMode（16进制）** | **显示内容参考样式** | **含义** |

    A cell is fixed when ALL of these hold for its stripped content:
      - does not start with '*'  (opening marker absent)
      - ends with '**'           (closing marker present)
      - contains an odd count of '**' tokens (unbalanced)

    Cells with an even '**' count (balanced inline bold, e.g.
    "请**检查请求URI是否正确。**") are intentionally left unchanged.
    """
    lines = content.split('\n')
    result = []
    for line in lines:
        if line.startswith('|') and '**' in line:
            parts = line.split('|')
            new_parts = []
            for cell in parts:
                stripped = cell.strip()
                if (stripped
                        and stripped[0] != '*'
                        and stripped.endswith('**')
                        and stripped.count('**') % 2 == 1):
                    # Preserve original leading/trailing whitespace of the cell
                    lstripped = cell.lstrip()
                    indent = cell[:len(cell) - len(lstripped)]
                    body = lstripped.rstrip()
                    trailing = lstripped[len(body):]
                    cell = f'{indent}**{body}{trailing}'
                new_parts.append(cell)
            line = '|'.join(new_parts)
        result.append(line)
    return '\n'.join(result)


def fix_redundant_cdn_images(content: str) -> str:
    """
    Remove empty-alt image links pointing to Huawei's contentcenter CDN
    (contentcenter-vali-drcn.dbankcdn.cn).

    These URLs carry signed, expiring query parameters (HW-CC-Date / HW-CC-Expire /
    HW-CC-Sign) and are used exclusively for decorative icons such as
    note_3.0-zh-cn.png, caution_3.0-zh-cn.png, and notice_3.0-zh-cn.png.
    Since they have no alt text and their signed URLs expire, they add no
    information value and only inflate file size.

    Two cases are handled:
      1. Inline: "text               ![](URL)" → "text" (image stripped, trailing
         whitespace removed by fix_trailing_whitespace in the same pipeline).
      2. Standalone: a line consisting solely of "![](URL)" is removed entirely to
         avoid leaving empty lines.
    """
    _INLINE = re.compile(
        r'\s*!\[\]\(https?://contentcenter-vali-drcn\.dbankcdn\.cn/[^)]+\)'
    )
    _STANDALONE = re.compile(
        r'^\s*!\[\]\(https?://contentcenter-vali-drcn\.dbankcdn\.cn/[^)]+\)\s*$'
    )
    lines = []
    for line in content.split('\n'):
        if _STANDALONE.match(line):
            continue                       # drop the whole line
        line = _INLINE.sub('', line)       # strip any inline occurrence
        lines.append(line)
    return '\n'.join(lines)


def fix_bold_label_spacing(content: str) -> str:
    """
    Insert a space between a bold section label and its inline value when
    they are directly adjacent (no space after the closing '**').

    Example:
        **起始版本：**5.1.0(18)               →  **起始版本：** 5.1.0(18)
        **系统能力：**SystemCapability.Foo     →  **系统能力：** SystemCapability.Foo
        **模型约束：**此接口仅可在Stage使用。  →  **模型约束：** 此接口仅可在Stage使用。

    The pattern matches any **label：** or **label:** immediately followed by a
    non-space character. Only inline content is affected; lines that already
    have a space (or are followed by a newline) are left unchanged.
    """
    _PAT = re.compile(r'(\*\*[^*\n]+[：:]\*\*)([^ \n])')
    return _PAT.sub(r'\1 \2', content)


def fix_indented_section_labels(content: str) -> str:
    """
    Remove spurious leading whitespace from API section-header lines.

    During HTML→Markdown conversion, section labels like **参数：** and
    **返回值：** sometimes inherit the indentation of their parent HTML element,
    producing lines like:

        "           **参数：**"  →  "**参数：**"
        "  **示例：**"           →  "**示例：**"

    Only lines whose stripped content starts with a bold-wrapped known section
    keyword are affected; other indented content is left unchanged.
    """
    _KEYWORDS = (
        r'参数|返回值|示例|系统能力|卡片能力|元服务API|元服务 API|起始版本'
        r'|模型约束|约束限制|使用说明|接口说明|权限列表|需要权限|错误码'
        r'|安全图像|Response Body|Response Header|Request Body|Request Path'
        r'|Request Query|Request path|request path|响应示例|调用示例'
    )
    _PAT = re.compile(rf'^\*\*(?:{_KEYWORDS})')

    result = []
    for line in content.split('\n'):
        if line and line[0] == ' ':
            stripped = line.lstrip()
            if _PAT.match(stripped):
                line = stripped
        result.append(line)
    return '\n'.join(result)


def fix_deprecated_sections(content: str) -> str:
    """
    Remove headings that contain '(deprecated)' and all of their body content.

    A "deprecated section" is defined as:
      - A Markdown heading (1–6 '#' characters) whose text contains
        '(deprecated)' (case-insensitive).
      - All lines that follow, up to (but not including) the next heading at
        the same or higher level (i.e. same or fewer '#' characters).

    Nested headings that are themselves inside a deprecated section are also
    removed, regardless of whether they carry '(deprecated)' themselves.

    Example:
        #### util.printf(deprecated)
        printf(format: string, ...args: Object[]): string
        …
        #### util.getErrorString(deprecated)
        →  (both sections and all their content are removed)

    Consecutive blank lines left by the removal are later collapsed by
    fix_excessive_blank_lines.
    """
    lines = content.split('\n')
    result: list[str] = []
    skip_level: int | None = None   # heading level currently being skipped

    for line in lines:
        m = re.match(r'^(#{1,6})\s', line)
        if m:
            level = len(m.group(1))
            if skip_level is not None:
                if level > skip_level:
                    # Deeper heading inside the deprecated section – skip it.
                    continue
                # Same or higher level heading – stop skipping.
                skip_level = None

            # Check whether this heading is itself deprecated.
            if re.search(r'\(deprecated\)', line, re.IGNORECASE):
                skip_level = level
                continue          # skip the deprecated heading line
        else:
            if skip_level is not None:
                continue          # skip body content of deprecated section

        result.append(line)

    return '\n'.join(result)


def fix_deprecated_table_rows(content: str) -> str:
    """
    Remove table rows where the **first column** contains 'deprecated'.

    Handles all observed variants:
      | type(deprecated)        | ...  →  (deprecated) suffix
      | DATE_FORMAT(deprecated21) | ...  →  (deprecatedN) with version number
      | numberdeprecated        | ...  →  inline without parentheses

    Only the first cell (between the first and second '|') is inspected, so
    rows whose *description* column merely mentions "deprecated" as prose are
    left untouched.
    """
    lines = content.split('\n')
    result: list[str] = []
    for line in lines:
        # ^\| ... first-cell-content-containing-deprecated ... \|
        if re.match(r'^\|[^|]*deprecated[^|]*\|', line, re.IGNORECASE):
            continue
        result.append(line)
    return '\n'.join(result)


# ── Pipeline ──────────────────────────────────────────────────────────────────

def fix_file(path: Path, dry_run: bool = False, lang: str = 'typescript',
             remove_deprecated: bool = True) -> bool:
    """
    Apply all fixers to *path*.
    Returns True if the file was (or would be) modified.
    """
    original = path.read_text(encoding='utf-8')
    content = original

    content = fix_duplicate_title(content)
    content = fix_orphaned_bold_markers(content)
    content = fix_asymmetric_bold(content)
    content = fix_h_tag_artifacts(content)
    content = fix_code_block_language(content, lang=lang)
    content = fix_broken_list_items(content)
    content = fix_version_suffixes(content)
    content = fix_table_spacing(content)
    content = fix_lone_backtick_in_table(content)
    content = fix_table_cell_asymmetric_bold(content)
    content = fix_redundant_cdn_images(content)
    content = fix_bold_label_spacing(content)
    content = fix_indented_section_labels(content)
    content = fix_trailing_whitespace(content)
    if remove_deprecated:
        content = fix_deprecated_sections(content)
        content = fix_deprecated_table_rows(content)
    content = fix_excessive_blank_lines(content)

    if content != original:
        if not dry_run:
            path.write_text(content, encoding='utf-8')
        return True
    return False


# ── CLI entry point ───────────────────────────────────────────────────────────

def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(
        description='Fix Markdown syntax errors in scraped HarmonyOS reference docs',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument('directory', help='Root directory to process recursively')
    ap.add_argument(
        '--dry-run', action='store_true',
        help='Report which files would change without writing anything',
    )
    ap.add_argument(
        '--lang', default='typescript',
        help='Language tag to add to bare code fences (default: typescript)',
    )
    ap.add_argument(
        '--remove-deprecated', action=argparse.BooleanOptionalAction, default=True,
        help='Remove headings containing "(deprecated)" and their entire body content (default: True)',
    )
    args = ap.parse_args()

    root = Path(args.directory)
    if not root.is_dir():
        sys.exit(f'Error: "{root}" is not a directory')

    md_files = sorted(root.rglob('*.md'))
    print(f'Scanning {len(md_files)} Markdown files under {root} …')

    changed: list[Path] = []
    for f in md_files:
        if fix_file(f, dry_run=args.dry_run, lang=args.lang,
                    remove_deprecated=args.remove_deprecated):
            changed.append(f)

    verb = 'Would fix' if args.dry_run else 'Fixed'
    for f in changed:
        print(f'  {verb}: {f.relative_to(root)}')

    print(
        f'\n{"[DRY RUN] " if args.dry_run else ""}'
        f'{verb} {len(changed)} / {len(md_files)} files.'
    )


if __name__ == '__main__':
    main()
