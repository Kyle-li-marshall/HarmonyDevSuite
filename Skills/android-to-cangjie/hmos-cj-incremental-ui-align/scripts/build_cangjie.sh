#!/bin/bash
###############################################################################
# build.sh - CLI Build Script for cj_telegram HarmonyOS Cangjie Project
#
# Usage:
#   ./build.sh              # Full build (assembleHap)
#   ./build.sh cangjie      # Cangjie-only compilation (faster feedback)
#   ./build.sh clean        # Clean build artifacts
#
# Output:
#   - Build log: scripts/build_output.log
#   - Exit code 0 = success, non-zero = failure
###############################################################################

set -euo pipefail

# ============================================================================
# Paths - defaults extracted from DevEco Studio build environment. Optional
# build.env entries (from lib/paths.py CONFIG) override them so the script ports
# across machines / SDK versions without edits. Supported keys: JAVA_HOME,
# DEVECO_SDK_HOME, DEVECO_CANGJIE_HOME, DEVECO_CANGJIE_PATH, CJ_PLUGIN_HVIGOR.
# ============================================================================

# Script directory (needed early: the build.env loader uses TOOLS_PYTHONPATH)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CORE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TOOLS_PYTHONPATH="$SCRIPT_DIR/lib"

DEVECO_HOME="/Applications/DevEco-Studio.app/Contents"

# build.env overrides from lib/paths.py CONFIG (machine-portable; no-op if unset)
while IFS='=' read -r _k _v; do
    [ -n "$_v" ] || continue
    case "$_k" in
        JAVA_HOME)           export JAVA_HOME="$_v" ;;
        DEVECO_SDK_HOME)     DEVECO_HOME="$(dirname "$_v")" ;;
        DEVECO_CANGJIE_HOME) DEVECO_CANGJIE_HOME="$_v" ;;
        DEVECO_CANGJIE_PATH) DEVECO_CANGJIE_PATH_CFG="$_v" ;;
        CJ_PLUGIN_HVIGOR)    CJ_PLUGIN_HVIGOR="$_v" ;;
    esac
done < <(PYTHONPATH="$TOOLS_PYTHONPATH" python3 -c '
from paths import CONFIG
for k, v in (CONFIG.get("build", {}).get("env", {}) or {}).items():
    print(f"{k}={v}")
')

# Cangjie SDK home: build.env / env override wins; otherwise auto-detect the
# newest installed SDK (DevEco upgrades bump this dir, e.g. 6.0 -> 6.1).
if [ -z "${DEVECO_CANGJIE_HOME:-}" ]; then
  _CJ_SDK_VER="$(ls -1 "$HOME/.cangjie-sdk" 2>/dev/null | sort -V | tail -1)"
  DEVECO_CANGJIE_HOME="$HOME/.cangjie-sdk/${_CJ_SDK_VER}/cangjie"
fi
if [ ! -d "$DEVECO_CANGJIE_HOME" ]; then
  echo "ERROR: Cangjie SDK not found at $DEVECO_CANGJIE_HOME (checked build.env + \$HOME/.cangjie-sdk/*)" >&2
  exit 1
fi

# Derived paths (recomputed after build.env overrides)
DEVECO_OH_NATIVE_HOME="$DEVECO_HOME/sdk/default/openharmony/native"
DEVECO_SDK_HOME="$DEVECO_HOME/sdk"
CANGJIE_HOME="$DEVECO_CANGJIE_HOME/build-tools"
NODE="$DEVECO_HOME/tools/node/bin/node"
HVIGORW="$DEVECO_HOME/tools/hvigor/bin/hvigorw.js"
PROJECT_DIR="$(PYTHONPATH="$TOOLS_PYTHONPATH" python3 -c 'from paths import TARGET_PROJECT_ROOT; print(TARGET_PROJECT_ROOT)')"
PROJECT_NAME="$(basename "$PROJECT_DIR")"
ENTRY_MODULE="$(PYTHONPATH="$TOOLS_PYTHONPATH" python3 -c 'from paths import TARGET_ENTRY_MODULE; print(TARGET_ENTRY_MODULE)')"
BUILD_LOG="$SCRIPT_DIR/build_output.log"

# ============================================================================
# Environment variables (replicate DevEco Studio build environment)
# ============================================================================
export DEVECO_CANGJIE_HOME
export DEVECO_OH_NATIVE_HOME
export DEVECO_SDK_HOME
export CANGJIE_HOME
export SDKROOT="/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk"

# Java Runtime for HAP signing (SignHap requires java)
if [ -z "${JAVA_HOME:-}" ]; then
    export JAVA_HOME="$DEVECO_HOME/jbr/Contents/Home"
fi

# Cangjie runtime paths
CJ_RUNTIME="$DEVECO_CANGJIE_HOME/build-tools/runtime/lib/darwin_aarch64_cjnative"
export DYLD_LIBRARY_PATH="$CJ_RUNTIME"
export LD_LIBRARY_PATH="$CJ_RUNTIME"

# PATH: include Cangjie tools
export PATH="$CJ_RUNTIME:$DEVECO_CANGJIE_HOME/build-tools/bin:$DEVECO_CANGJIE_HOME/build-tools/tools/bin:$DEVECO_HOME/tools/node/bin:/bin:/usr/bin:/opt/homebrew/bin:$PATH"

# Cangjie plugin activation:
# DEVECO_CANGJIE_PATH tells cangjie-build-support that we're running as a CLI tool
# (isCommandToolLines() check). Must point to a directory containing oh-uni-package.json.
export DEVECO_CANGJIE_PATH="${DEVECO_CANGJIE_PATH_CFG:-$DEVECO_CANGJIE_HOME}"
# NODE_PATH lets hvigor's Node.js resolve @ohos/cangjie-build-support from the
# DevEco Studio cangjie plugin directory (symlinked as @ohos/cangjie-build-support).
CJ_PLUGIN_HVIGOR="${CJ_PLUGIN_HVIGOR:-$HOME/Library/Application Support/Huawei/DevEcoStudio6.1/plugins/devecostudio-cangjie-plugin-mac-arm-6.1.1.280/lib/hvigor}"
export NODE_PATH="$CJ_PLUGIN_HVIGOR"

# Cangjie library paths (used by cjpm.toml)
export AARCH64_LIBS="$DEVECO_CANGJIE_HOME/api/lib/linux_ohos_aarch64_cjnative/ohos"
export AARCH64_MACRO_LIBS="$DEVECO_CANGJIE_HOME/api/macro/ohos"
export AARCH64_KIT_LIBS="$DEVECO_CANGJIE_HOME/api/lib/linux_ohos_aarch64_cjnative/kit"
export X86_64_OHOS_LIBS="$DEVECO_CANGJIE_HOME/api/lib/linux_ohos_x86_64_cjnative/ohos"
export X86_64_OHOS_MACRO_LIBS="$DEVECO_CANGJIE_HOME/api/macro/ohos"
export X86_64_OHOS_KIT_LIBS=""
export AARCH64_TPC_LIBS=""
export X86_TPC_LIBS=""
export X86_64_WIN_TPC_MACRO_LIBS=""
export AARCH64_DARWIN_TPC_MACRO_LIBS=""
export X86_64_DARWIN_TPC_MACRO_LIBS=""
export AARCH64_SYSTEM_LIBS=""
export X86_64_LINUX_TPC_MACRO_LIBS=""

# Compile conditions (same as DevEco Studio uses)
SYSCAP_CONFIG="$PROJECT_DIR/.idea/.deveco/cangjie/syscap_api_config.json"
if [ ! -f "$SYSCAP_CONFIG" ] || ! grep -q '"deviceSysCap"' "$SYSCAP_CONFIG" 2>/dev/null; then
    # The .idea/ directory may be gitignored and not checked out. If this file is
    # missing OR empty (the `{"syscaps":[],"apis":[]}` placeholder hit cjc
    # 1.1.0-beta.10 NPE), populate it with a real Modules.entry.deviceSysCap
    # mapping so the compiler doesn't ICE on `--cfg APILevel_syscap=`.
    if [ ! -f "$SYSCAP_CONFIG" ]; then
        echo "[!] syscap_api_config.json not found at $SYSCAP_CONFIG"
    else
        echo "[!] syscap_api_config.json at $SYSCAP_CONFIG missing deviceSysCap (would trigger cjc NPE)"
    fi
    mkdir -p "$(dirname "$SYSCAP_CONFIG")"
    cat > "$SYSCAP_CONFIG" <<'JSON'
{
  "Modules": {
    "entry": {
      "deviceSysCap": {
        "phone": [
          "/Applications/DevEco-Studio.app/Contents/sdk/default/hms/ets/api/device-define/phone-hmos.json",
          "/Applications/DevEco-Studio.app/Contents/sdk/default/hms/ets/api/device-define/phone.json"
        ]
      }
    }
  },
  "apiLevel": 22
}
JSON
    echo "[*] Populated syscap_api_config.json with default deviceSysCap (worktree / clean environment)"
fi
export COMPILE_CONDITION_ENTRY="APILevel_level=22,product=default,APILevel_syscap=$SYSCAP_CONFIG,target=default"
export COMPILE_CONDITION="$COMPILE_CONDITION_ENTRY"

# Resource ID index — the @r() macro reads this to resolve resource names →
# numeric ids at compile time. hvigor regenerates it during `assembleHap`; in
# `cangjie` mode (no hvigor) we just point at the last-known location so
# rebuilds work without re-running a full hvigor pass.
export idDefined="$PROJECT_DIR/$ENTRY_MODULE/build/default/intermediates/res/default/ids_map/id_defined.json"

# Module info
export bundleName="$(PYTHONPATH="$TOOLS_PYTHONPATH" python3 -c 'from paths import read_target_bundle_name; print(read_target_bundle_name())')"
export moduleName="$ENTRY_MODULE"
export moduleType="hap"

# ============================================================================
# Build modes
# ============================================================================
BUILD_MODE="${1:-full}"

echo "======================================"
echo "  $PROJECT_NAME CLI Build"
echo "  Mode: $BUILD_MODE"
echo "  Time: $(date '+%Y-%m-%d %H:%M:%S')"
echo "======================================"

cd "$PROJECT_DIR"

case "$BUILD_MODE" in
    cangjie)
        # Fast mode: only compile Cangjie code via cjpm
        echo "[*] Running Cangjie-only compilation (cjpm build)..."
        echo "[*] Working directory: $PROJECT_DIR/$ENTRY_MODULE"
        cd "$PROJECT_DIR/$ENTRY_MODULE"
        
        cjpm build \
            --target=aarch64-linux-ohos \
            -j8 \
            --target-dir=build/default/intermediates/cj/build/default \
            --debug \
            2>&1 | tee "$BUILD_LOG"
        
        EXIT_CODE=${PIPESTATUS[0]}
        ;;
    
    full)
        # Full mode: assembleHap via hvigorw (includes Cangjie + ArkTS + packaging)
        echo "[*] Running full assembleHap build..."
        echo "[*] Working directory: $PROJECT_DIR"
        
        "$NODE" "$HVIGORW" assembleHap \
            --mode module \
            -p module=entry@default \
            -p product=default \
            --no-daemon \
            2>&1 | tee "$BUILD_LOG"

        EXIT_CODE=${PIPESTATUS[0]}
        # hvigorw assembleHap can exit 0 even when the build actually failed
        # (failure shows only as log text). Trust hvigor's positive success
        # marker: if it's absent, force a non-zero exit so callers (e2e
        # Coordinator's deploy prerequisite) don't install a stale/broken HAP.
        if [ "${EXIT_CODE:-0}" -eq 0 ] && ! grep -q "BUILD SUCCESSFUL" "$BUILD_LOG"; then
            echo "[!] hvigorw returned 0 but log has no 'BUILD SUCCESSFUL' marker — treating as FAILED"
            EXIT_CODE=1
        fi
        ;;

    clean)
        echo "[*] Cleaning build artifacts..."
        cd "$PROJECT_DIR/$ENTRY_MODULE"
        cjpm clean 2>&1 | tee "$BUILD_LOG"
        EXIT_CODE=${PIPESTATUS[0]}
        
        # Also clean hvigor build output
        rm -rf "$PROJECT_DIR/$ENTRY_MODULE/build"
        echo "[*] Cleaned $ENTRY_MODULE/build directory"
        ;;
    
    *)
        echo "Usage: $0 [cangjie|full|clean]"
        echo "  cangjie  - Cangjie-only compilation (fast feedback)"
        echo "  full     - Full assembleHap build (default)"
        echo "  clean    - Clean build artifacts"
        exit 1
        ;;
esac

# Parser-independent dropped-package guard (S-003). cjpm can exit 0 while
# SILENTLY dropping a whole package subtree from compilation, emitting only:
#   "there is no '.cj' file in directory '<dir>', and its subdirectories will
#    not be scanned as source code"
# parse_build_log.py now flags this too, but we ALSO check the raw log here with
# a plain grep, so a parser regression cannot re-blind this check.
if [ "$BUILD_MODE" != "clean" ] && [ "${EXIT_CODE:-0}" -eq 0 ] \
   && grep -q "will not be scanned as source code" "$BUILD_LOG"; then
    echo "[!] cjpm dropped a package subtree (S-003): a declared package was NOT compiled."
    echo "    Treating as FAILED. Fix (S-003): for each parent directory with no .cj file,"
    echo "    add a placeholder {dir}.cj containing only its 'package' declaration."
    grep -n "will not be scanned as source code" "$BUILD_LOG" | head -5 | sed 's/^/    /'
    EXIT_CODE=1
fi

echo ""
echo "======================================"
if [ "${EXIT_CODE:-0}" -eq 0 ]; then
    echo "  BUILD SUCCESSFUL"
else
    echo "  BUILD FAILED (exit code: $EXIT_CODE)"
fi
echo "  Log: $BUILD_LOG"
echo "======================================"

exit "${EXIT_CODE:-0}"
