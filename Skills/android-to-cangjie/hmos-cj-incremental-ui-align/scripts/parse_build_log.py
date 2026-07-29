#!/usr/bin/env python3
"""
parse_build_log.py - Parse Cangjie/hvigor build output into structured JSON.

Parses build_output.log (from build.sh) and extracts:
- Compilation errors with file, line, column, message
- Macro expansion errors
- Linker errors
- Warning messages
- Build summary

Usage:
    python3 parse_build_log.py                          # Parse default log
    python3 parse_build_log.py /path/to/build.log       # Parse specific log
    python3 parse_build_log.py --summary                # Print brief summary only
    python3 parse_build_log.py --project <dir> <log>    # Override project root for path shortening

Output: JSON to stdout (structured error report)
"""

import re
import sys
import json
import os
from pathlib import Path

TOOLS_ROOT = Path(__file__).resolve().parent / "lib"
sys.path.insert(0, str(TOOLS_ROOT))

from paths import TARGET_PROJECT_ROOT

# ANSI escape code removal (covers \x1b[...m and bare [...m with common codes)
ANSI_ESCAPE = re.compile(r'\x1b\[[0-9;]*m|\[(?:9[0-9]|[0-9]{1,2})m')

# Will be set at runtime; defaults to workflow config value
_PROJECT_ROOTS: list[Path] = []

def strip_ansi(text: str) -> str:
    """Remove ANSI escape codes from text."""
    return ANSI_ESCAPE.sub('', text)


def parse_build_log(log_path: str) -> dict:
    """Parse a build log file and return structured error information."""
    
    if not os.path.exists(log_path):
        return {
            "success": False,
            "parse_error": f"Log file not found: {log_path}",
            "error_count": 0,
            "warning_count": 0,
            "errors": [],
            "warnings": [],
            "raw_summary": ""
        }
    
    with open(log_path, 'r', encoding='utf-8', errors='replace') as f:
        raw_content = f.read()
    
    # Strip hvigor/build-system wrappers
    lines = []
    for line in raw_content.split('\n'):
        # Remove hvigor log prefix: [timestamp] [LEVEL] debug-file - 
        stripped = re.sub(r'^\[[\d\-T:.]+\]\s*\[(DEBUG|INFO|ERROR|WARN)\]\s*debug-file\s*-\s*', '', line)
        # Remove hvigor output prefix: > hvigor 
        stripped = re.sub(r'^>\s*hvigor\s*', '', stripped)
        lines.append(stripped)
    
    content = '\n'.join(lines)
    clean_content = strip_ansi(content)
    clean_lines = clean_content.split('\n')
    
    errors = []
    warnings = []
    
    # =========================================================================
    # Pattern 1: Standard Cangjie compiler errors
    # Format:
    #   error: <message>
    #      ==> /path/to/file.cj:LINE:COL:
    #       |
    #   LINE | <source code>
    #       |  ^
    # =========================================================================
    
    i = 0
    while i < len(clean_lines):
        line = clean_lines[i].strip()
        
        # Match: error: <message>
        error_match = re.match(r'^error:\s*(.+)$', line)
        if error_match:
            error_msg = error_match.group(1).strip()
            
            # Skip linker errors (LD_LIBRARY_PATH) - too noisy
            if error_msg.startswith('LD_LIBRARY_PATH='):
                i += 1
                # Collect linker error as a single entry
                errors.append({
                    "type": "linker_error",
                    "file": "",
                    "line": 0,
                    "column": 0,
                    "message": "Linker error: command failed (check library paths)",
                    "context": "",
                    "notes": []
                })
                continue
            
            # Look ahead for file location: ==> /path:line:col:
            file_path = ""
            line_num = 0
            col_num = 0
            context_lines = []
            notes = []
            
            j = i + 1
            in_note_section = False
            current_note_key = ""
            note_content_lines = []
            while j < len(clean_lines) and j < i + 500:
                next_line = clean_lines[j].strip()
                
                # Match: ==> /path/to/file.cj:123:45:
                loc_match = re.match(r'^==>\s*(.+?):(\d+):(\d+):', next_line)
                if loc_match and file_path == "":
                    file_path = loc_match.group(1)
                    line_num = int(loc_match.group(2))
                    col_num = int(loc_match.group(3))
                
                # Match code context: 123 | <code> (only before first note)
                if not in_note_section:
                    code_match = re.match(r'^(\d+)\s*\|\s*(.*)$', next_line)
                    if code_match:
                        context_lines.append(f"{code_match.group(1)}| {code_match.group(2)}")
                
                # Capture error pointer: ^ expected N arguments, found M
                # (appears as "| ^ message" or "^ message" after pipe prefix)
                pointer_match = re.search(r'\^\s*(expected .+|undeclared .+|cannot find .+|type mismatch.+|redefinition .+)', next_line)
                if pointer_match and not in_note_section:
                    context_lines.append(f"    ^ {pointer_match.group(1)}")
                
                # Match note lines
                note_match = re.match(r'^note:\s*(.+)$', next_line)
                if note_match:
                    # Flush previous note content
                    if current_note_key == "found candidate" and note_content_lines:
                        notes.append(f"found candidate: {' '.join(note_content_lines)}")
                        note_content_lines = []
                    in_note_section = True
                    current_note_key = note_match.group(1)
                    if current_note_key != "found candidate":
                        notes.append(current_note_key)
                
                # Capture "found candidate" init signature (/* N.M */ public init(...))
                if current_note_key == "found candidate":
                    init_match = re.search(r'public init\(.+\)', next_line)
                    if init_match:
                        note_content_lines.append(init_match.group(0))
                
                # Stop at next error or build summary
                if next_line.startswith('error:') and j > i + 1:
                    break
                if re.match(r'^\d+ errors? generated', next_line):
                    break
                if next_line.startswith('Error: failed to compile'):
                    break
                if next_line.startswith('Error: cjpm build failed'):
                    break
                
                j += 1
            
            # Flush final note content
            if current_note_key == "found candidate" and note_content_lines:
                notes.append(f"found candidate: {' '.join(note_content_lines)}")
            
            # Make file path relative to project for readability
            file_path = make_relative(file_path)
            
            errors.append({
                "type": "compile_error",
                "file": file_path,
                "line": line_num,
                "column": col_num,
                "message": error_msg,
                "context": '\n'.join(context_lines[:6]),
                "notes": notes
            })
            
            i = j
            continue
        
        # =====================================================================
        # Pattern 2: Macro evaluation errors 
        # Format:
        #   error: macro evaluation has failed for macro call 'XXX'
        #   N:LINE:COL: error: <message>
        # =====================================================================
        
        macro_inline_match = re.match(r'^(\d+):(\d+):(\d+):\s*error:\s*(.+)$', line)
        if macro_inline_match:
            # This is a macro error detail line (N:LINE:COL: error: msg)
            line_num = int(macro_inline_match.group(2))
            col_num = int(macro_inline_match.group(3))
            error_msg = macro_inline_match.group(4).strip()
            
            errors.append({
                "type": "macro_error",
                "file": "",  # File not directly specified in this format
                "line": line_num,
                "column": col_num,
                "message": error_msg,
                "context": "",
                "notes": ["Error within macro expansion"]
            })
            
            i += 1
            continue
        
        # =====================================================================
        # Pattern 3: Hvigor build errors
        # Format: ERROR: Failed :module:task...
        #         ERROR: NNNNNNNN <Category>
        #         Error Message: <details>
        # =====================================================================
        
        hvigor_fail_match = re.match(r'^ERROR:\s+Failed\s+:(.+?)\.\.\.', line)
        if hvigor_fail_match:
            task_name = hvigor_fail_match.group(1)
            error_detail = ""
            j = i + 1
            while j < len(clean_lines) and j < i + 10:
                next_line = clean_lines[j].strip()
                em_match = re.match(r'^Error Message:\s*(.+)$', next_line)
                if em_match:
                    error_detail = em_match.group(1)
                    break
                err_desc = re.match(r'^ERROR:\s+(\d+\s+.+)$', next_line)
                if err_desc:
                    error_detail = err_desc.group(1)
                # Stop before inner compiler errors so they get parsed normally
                if next_line.startswith('error:'):
                    break
                j += 1
            
            errors.append({
                "type": "hvigor_error",
                "file": "",
                "line": 0,
                "column": 0,
                "message": f"Task {task_name} failed: {error_detail}" if error_detail else f"Task {task_name} failed",
                "context": "",
                "notes": []
            })
            i += 1
            continue
        
        # =====================================================================
        # Pattern 3b: ArkTS compiler errors
        # Format:  N ERROR: NNNNNNN ArkTS Compiler Error
        #          Error Message: <msg>. At File: /path:line:col
        # =====================================================================
        
        arkts_match = re.match(r'^\d+\s+ERROR:\s+\d+\s+ArkTS Compiler Error', line)
        if arkts_match:
            j = i + 1
            arkts_msg = ""
            arkts_file = ""
            arkts_line = 0
            arkts_col = 0
            # Collect all lines of Error Message (may span multiple lines)
            msg_lines = []
            in_msg = False
            while j < len(clean_lines) and j < i + 15:
                next_line = clean_lines[j]
                em_match = re.match(r'^Error Message:\s*(.*)$', next_line.strip())
                if em_match:
                    msg_lines.append(em_match.group(1))
                    in_msg = True
                    j += 1
                    continue
                if in_msg:
                    stripped = next_line.strip()
                    if stripped == '' or re.match(r'^\d+\s+(ERROR|WARN):', stripped) or stripped.startswith('COMPILE RESULT'):
                        break
                    msg_lines.append(stripped)
                j += 1
            
            full_msg = ' '.join(msg_lines)
            at_match = re.search(r'At File:\s*(.+?):(\d+):(\d+)', full_msg)
            if at_match:
                arkts_file = make_relative(at_match.group(1))
                arkts_line = int(at_match.group(2))
                arkts_col = int(at_match.group(3))
                arkts_msg = full_msg[:full_msg.index('At File:')].strip().rstrip('.')
            else:
                arkts_msg = full_msg
            
            if arkts_msg:
                errors.append({
                    "type": "arkts_error",
                    "file": arkts_file,
                    "line": arkts_line,
                    "column": arkts_col,
                    "message": arkts_msg,
                    "context": "",
                    "notes": []
                })
            i = j
            continue
        
        # Skip non-actionable hvigor ERROR lines (already handled above)
        if re.match(r'^ERROR:\s+', line) and not line.startswith('error:'):
            i += 1
            continue
        
        # =====================================================================
        # Pattern 4: Warning lines
        # =====================================================================
        
        # =====================================================================
        # Pattern 4a: Numbered ArkTS warnings (N WARN: ArkTS:WARN File: ...)
        # =====================================================================
        arkts_warn_match = re.match(r'^(\d+)\s+WARN:\s+(?:WARN:\s+)?ArkTS:WARN\s+File:\s*(.+)', line)
        if arkts_warn_match:
            warn_file = arkts_warn_match.group(2).strip()
            if 'oh_modules/' in warn_file:
                i += 1
                continue
            warn_detail = ""
            j = i + 1
            if j < len(clean_lines):
                warn_detail = clean_lines[j].strip()
            warnings.append({
                "message": f"ArkTS: {warn_detail}",
                "file": make_relative(warn_file)
            })
            i += 1
            continue

        # =====================================================================
        # Pattern 4b: General warnings
        # =====================================================================
        warning_match = re.match(r'^(?:warning|Warning|WARN):\s*(.+)$', line)
        if warning_match:
            warn_msg = warning_match.group(1).strip()
            # Skip ArkTS dependency warnings that leak through without numbering
            if 'ArkTS:WARN' in warn_msg and 'oh_modules/' in warn_msg:
                i += 1
                continue
            if warn_msg.startswith('ArkTS:WARN'):
                i += 1
                continue
            # DROPPED PACKAGE (S-003): cjpm prints this warning AND exits 0 while
            # silently dropping a whole package subtree from compilation. It is
            # the single most actionable build signal — never skip it. Capture as
            # a blocking error so success determination can fail the build;
            # swallowing it here would blind the build check.
            if ("no '.cj' file in directory" in warn_msg
                    or "will not be scanned as source code" in warn_msg):
                dir_match = re.search(r"directory '([^']+)'", warn_msg)
                dropped_dir = make_relative(dir_match.group(1)) if dir_match else "<unknown>"
                errors.append({
                    "type": "dropped_package",
                    "file": dropped_dir,
                    "line": 0,
                    "column": 0,
                    "message": (
                        "cjpm dropped this package directory from compilation "
                        "(no direct .cj file; its subdirectories were not scanned). "
                        "Missing intermediate package-root placeholder (S-003) — "
                        "add a placeholder {dir}.cj with only its 'package' declaration."
                    ),
                    "context": warn_msg,
                    "notes": []
                })
                i += 1
                continue
            if "experimental" in warn_msg:
                i += 1
                continue
            if "dependency which is not installed" in warn_msg:
                i += 1
                continue
            if "Missing module info for local modules" in warn_msg:
                i += 1
                continue
            if "version number" in warn_msg and "SemVer" in warn_msg:
                i += 1
                continue
            if "targetSdkVersion" in warn_msg:
                i += 1
                continue
            if "not hpx environment" in warn_msg:
                i += 1
                continue
            if "For details about ArkTS syntax" in warn_msg:
                i += 1
                continue
            warnings.append({
                "message": warn_msg
            })
            i += 1
            continue
        
        i += 1
    
    # =========================================================================
    # Determine overall success
    # =========================================================================
    
    build_successful = False
    raw_summary = ""
    
    # Check for success indicators
    if 'cjpm build success' in clean_content:
        build_successful = True
        raw_summary = "cjpm build success"
    
    if 'BUILD SUCCESSFUL' in clean_content:
        build_successful = True
        summary_match = re.search(r'BUILD SUCCESSFUL in (.+)', clean_content)
        if summary_match:
            raw_summary = f"BUILD SUCCESSFUL in {summary_match.group(1)}"
    
    # Check for failure indicators
    if 'cjpm build failed' in clean_content:
        build_successful = False
        raw_summary = "cjpm build failed"
    
    if 'BUILD FAILED' in clean_content:
        build_successful = False
        summary_match = re.search(r'BUILD FAILED in (.+)', clean_content)
        if summary_match:
            raw_summary = f"BUILD FAILED in {summary_match.group(1)}"
    
    if 'COMPILE RESULT:FAIL' in clean_content:
        build_successful = False
        result_match = re.search(r'COMPILE RESULT:FAIL\s*\{(.+?)\}', clean_content)
        compile_summary = result_match.group(1) if result_match else "compilation failed"
        if not raw_summary:
            raw_summary = f"COMPILE RESULT:FAIL {{{compile_summary}}}"
        else:
            raw_summary += f" | ArkTS: FAIL {{{compile_summary}}}"
    
    # DROPPED PACKAGE override (S-003): cjpm exits 0 (prints 'cjpm build success')
    # even when it silently drops a package subtree. A dropped package means real
    # code was NOT compiled, so the build must FAIL regardless of the success
    # string. This is the override that closes that blind spot — failing here
    # fails the build.
    dropped_packages = [e for e in errors if e.get("type") == "dropped_package"]
    if dropped_packages:
        build_successful = False
        dropped_note = (
            f"DROPPED PACKAGE(S): {len(dropped_packages)} directory(ies) not scanned "
            f"as source code (S-003) — build is NOT trustworthy"
        )
        raw_summary = f"{dropped_note} | {raw_summary}" if raw_summary else dropped_note

    # Extract error count from summary line
    count_match = re.search(r'(\d+) errors? generated', clean_content)
    reported_error_count = int(count_match.group(1)) if count_match else len(errors)
    
    # Deduplicate errors (same file + line + message)
    seen = set()
    unique_errors = []
    for err in errors:
        key = (err['file'], err['line'], err['message'])
        if key not in seen:
            seen.add(key)
            unique_errors.append(err)
    
    return {
        "success": build_successful,
        "error_count": len(unique_errors),
        "warning_count": len(warnings),
        "reported_error_count": reported_error_count,
        "errors": unique_errors,
        "warnings": warnings,
        "raw_summary": raw_summary
    }


def make_relative(path: str) -> str:
    """Convert absolute path to relative project path."""
    normalized = path.replace("\\", "/")

    # Try each known project root (explicit --project first, then config default)
    for root in _PROJECT_ROOTS:
        root_posix = root.as_posix()
        if root_posix in normalized:
            parts = normalized.split(root_posix + "/", 1)
            if len(parts) == 2:
                normalized = parts[1]
                break

    # Shorten oh_modules/.ohpm/ hash paths for readability
    #   oh_modules/.ohpm/@scope+pkg@hash=/oh_modules/@scope/pkg/src/...
    #   => (dep)@scope/pkg/src/...
    ohpm_match = re.search(r'oh_modules/\.ohpm/[^/]+/oh_modules/(.+)$', normalized)
    if ohpm_match:
        return f"(dep){ohpm_match.group(1)}"

    return normalized


def format_summary(result: dict) -> str:
    """Format a human-readable summary."""
    lines = []
    
    if result.get("parse_error"):
        lines.append(f"PARSE ERROR: {result['parse_error']}")
        return '\n'.join(lines)
    
    status = "SUCCESS" if result["success"] else "FAILED"
    lines.append(f"Build Status: {status}")
    reported = result.get('reported_error_count', result['error_count'])
    if reported != result['error_count']:
        lines.append(f"Errors: {result['error_count']} parsed ({reported} reported by compiler), Warnings: {result['warning_count']}")
    else:
        lines.append(f"Errors: {result['error_count']}, Warnings: {result['warning_count']}")
    
    if result.get("raw_summary"):
        lines.append(f"Summary: {result['raw_summary']}")
    
    if result["errors"]:
        lines.append("")
        lines.append("=== Errors ===")
        for i, err in enumerate(result["errors"], 1):
            loc = ""
            if err["file"]:
                loc = f" at {err['file']}:{err['line']}:{err['column']}"
            lines.append(f"  [{i}] {err['type']}{loc}")
            lines.append(f"      {err['message']}")
            if err["context"]:
                for ctx_line in err["context"].split('\n')[:3]:
                    lines.append(f"      > {ctx_line}")
            if err["notes"]:
                for note in err["notes"][:2]:
                    lines.append(f"      note: {note}")
    
    return '\n'.join(lines)


def _auto_detect_project_root(log_path: str) -> 'Path | None':
    """Try to detect the project root from log content (Overriding project directory: ...)."""
    try:
        with open(log_path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                m = re.search(r'Overriding project directory:\s*(\S+)', strip_ansi(line))
                if m:
                    p = Path(m.group(1))
                    if p.is_dir():
                        return p
                m2 = re.search(r'Project:\s*(\S+)', strip_ansi(line))
                if m2:
                    p = Path(m2.group(1))
                    if p.is_dir():
                        return p
    except Exception:
        pass
    return None


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    default_log = os.path.join(script_dir, 'build_output.log')

    log_path = default_log
    summary_only = False
    project_override = None

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == '--summary':
            summary_only = True
        elif args[i] in ('--help', '-h'):
            print(__doc__)
            sys.exit(0)
        elif args[i] == '--project':
            i += 1
            if i < len(args):
                project_override = Path(args[i]).resolve()
        else:
            log_path = args[i]
        i += 1

    # Build the list of project roots for make_relative()
    if project_override:
        _PROJECT_ROOTS.append(project_override)
    detected = _auto_detect_project_root(log_path)
    if detected and detected not in _PROJECT_ROOTS:
        _PROJECT_ROOTS.append(detected)
    _PROJECT_ROOTS.append(TARGET_PROJECT_ROOT)

    result = parse_build_log(log_path)

    if summary_only:
        print(format_summary(result))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
