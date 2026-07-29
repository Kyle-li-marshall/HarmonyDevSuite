#!/bin/bash
###############################################################################
# build_wrapper.sh - entry point for the Cangjie build.
#
# build_cangjie.sh and parse_build_log.py resolve the target project through
# lib/paths.py, which reads the project root from the HOMETRANS_HARMONY_PROJECT_DIR
# env var. This wrapper validates the project, exports that var, then delegates
# to build_cangjie.sh.
#
# Usage:
#   build_wrapper.sh <harmony_project_dir> [cangjie|clean]   # default: cangjie
#
# Env (optional overrides; auto-detected when unset):
#   DEVECO_CANGJIE_HOME   Cangjie SDK home (else newest under ~/.cangjie-sdk/*)
#   HOMETRANS_ENTRY_MODULE  entry module name (default "entry")
#
# Output:
#   - delegates to build_cangjie.sh; build log at scripts/build_output.log
#   - exit code 0 = success, non-zero = failure
###############################################################################

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

HARMONY_PROJECT_DIR="${1:-}"
BUILD_MODE="${2:-cangjie}"

if [ -z "$HARMONY_PROJECT_DIR" ]; then
    echo "ERROR: harmony_project_dir is required" >&2
    echo "Usage: build_wrapper.sh <harmony_project_dir> [cangjie|clean]" >&2
    exit 1
fi

# Normalize to absolute path
HARMONY_PROJECT_DIR="$(cd "$HARMONY_PROJECT_DIR" && pwd)"

if [ ! -f "$HARMONY_PROJECT_DIR/AppScope/app.json5" ]; then
    echo "ERROR: $HARMONY_PROJECT_DIR does not look like a HarmonyOS project (no AppScope/app.json5)" >&2
    exit 1
fi

# lib/paths.py (HomeTrans adapter) reads the target project from this env var.
export HOMETRANS_HARMONY_PROJECT_DIR="$HARMONY_PROJECT_DIR"

echo "[build_wrapper] target project: $HARMONY_PROJECT_DIR"
echo "[build_wrapper] mode: $BUILD_MODE"

bash "$SCRIPT_DIR/build_cangjie.sh" "$BUILD_MODE"
