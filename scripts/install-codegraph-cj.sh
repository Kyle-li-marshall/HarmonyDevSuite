#!/usr/bin/env bash
#
# One-step installer for codegraph-cj — the Cangjie-capable CodeGraph fork that
# `ht init` registers as the `codegraph` MCP server (used by requirement-spec
# generation and by the code-reviewer agent).
#
# Why a script instead of `npm i -g @colbymchenry/codegraph`:
#   - the npm registry package is the UPSTREAM CodeGraph (no Cangjie support);
#     the Cangjie fork is only on GitHub, so we clone + build from source.
#   - a source install runs on the SYSTEM Node at runtime, and codegraph
#     requires Node 22.5–24.x there (Node 25 is blocked upstream — V8 wasm JIT
#     bug crashes grammar loads; Node <22.5 lacks the built-in node:sqlite).
#     The npm release sidesteps this with a vendored runtime; a source install
#     cannot, so this script finds a suitable Node and pins the launcher to it.
#   - the grammar ships as a prebuilt wasm — no C/C++ toolchain needed.
#
# Usage:
#   bash scripts/install-codegraph-cj.sh            # install if missing
#   bash scripts/install-codegraph-cj.sh --force    # reinstall even if present
#
# Override the source if your fork lives elsewhere:
#   CODEGRAPH_CJ_REPO=<git-url> CODEGRAPH_CJ_REF=<branch> bash scripts/install-codegraph-cj.sh
set -euo pipefail

REPO="${CODEGRAPH_CJ_REPO:-https://github.com/PoivronMax/codegraph.git}"
REF="${CODEGRAPH_CJ_REF:-feat/cangjie-support}"
FORCE="${1:-}"

if command -v codegraph >/dev/null 2>&1 && [ "$FORCE" != "--force" ]; then
  echo "codegraph already installed: $(command -v codegraph) ($(codegraph --version 2>/dev/null || echo '?'))"
  echo "Re-run with --force to reinstall (e.g. to switch to the Cangjie fork)."
  exit 0
fi

command -v git >/dev/null 2>&1 || { echo "ERROR: git not found on PATH."; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "ERROR: node/npm not found on PATH."; exit 1; }

# ── Find a runtime Node in [22.5, 25) ────────────────────────────────────────
# Build/global-install can run on any Node; only the RUNTIME needs 22.5–24.x.
node_ok() {
  local v major minor
  v="$("$1" --version 2>/dev/null | sed 's/^v//')" || return 1
  major="${v%%.*}"
  minor="$(echo "$v" | cut -d. -f2)"
  if [ "$major" = "22" ] && [ "$minor" -ge 5 ]; then return 0; fi
  if [ "$major" = "23" ] || [ "$major" = "24" ]; then return 0; fi
  return 1
}

RUNTIME_NODE=""
CANDIDATES=""
if command -v node >/dev/null 2>&1; then
  CANDIDATES="$(command -v node)"
fi
if [ -d "$HOME/.nvm/versions/node" ]; then
  # newest acceptable major first; `ls` exits non-zero when a glob has no match,
  # which set -e would treat as fatal — always succeed via `|| true`.
  NVM_NODES="$( { ls -d "$HOME/.nvm/versions/node"/v24.*/bin/node "$HOME/.nvm/versions/node"/v23.*/bin/node "$HOME/.nvm/versions/node"/v22.*/bin/node 2>/dev/null || true; } | sort -Vr)"
  CANDIDATES="$CANDIDATES
$NVM_NODES"
fi
if command -v brew >/dev/null 2>&1; then
  BREW22="$(brew --prefix node@22 2>/dev/null || true)"
  [ -n "$BREW22" ] && CANDIDATES="$CANDIDATES
$BREW22/bin/node"
fi
while IFS= read -r cand; do
  [ -n "$cand" ] && [ -x "$cand" ] || continue
  if node_ok "$cand"; then RUNTIME_NODE="$cand"; break; fi
done <<EOF
$CANDIDATES
EOF

if [ -z "$RUNTIME_NODE" ]; then
  echo "ERROR: no Node.js 22.5–24.x found (checked PATH, ~/.nvm, Homebrew node@22)."
  echo "codegraph needs it at runtime: Node 25 is blocked (V8 wasm JIT bug),"
  echo "and Node <22.5 lacks the built-in node:sqlite. Install one, e.g.:"
  echo "    nvm install 22            # https://github.com/nvm-sh/nvm"
  echo "    brew install node@22      # macOS Homebrew"
  echo "then re-run this script."
  exit 1
fi
echo "Runtime Node: $RUNTIME_NODE ($("$RUNTIME_NODE" --version))"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

echo "Cloning $REPO (ref: $REF) ..."
git clone --depth 1 --branch "$REF" "$REPO" "$WORK/codegraph-cj"

cd "$WORK/codegraph-cj"
echo "Installing dependencies ..."
npm install
echo "Building (tsc + assets, includes the prebuilt Cangjie grammar wasm) ..."
npm run build
echo "Installing globally (npm install -g . --install-links) ..."
# --install-links forces npm to pack+extract a real copy into the global
# node_modules. Without it, npm 7+ (install-links=false by default) SYMLINKS the
# global package to this source dir — which the `rm -rf "$WORK"` trap then
# deletes on exit, leaving a dangling global command. The flag keeps the copy
# self-contained so the temp clone can be safely removed.
npm install -g . --install-links

# ── Pin the launcher to the runtime Node ─────────────────────────────────────
# npm's generated bin uses `#!/usr/bin/env node`, i.e. whatever node is first on
# PATH (possibly the blocked Node 25). Replace it with a wrapper pinned to the
# detected runtime — editors spawning the MCP server then always get a good Node.
GLOBAL_ROOT="$(npm root -g)"
ENTRY="$GLOBAL_ROOT/@colbymchenry/codegraph/dist/bin/codegraph.js"
BIN="$(npm prefix -g)/bin/codegraph"
[ -f "$ENTRY" ] || { echo "ERROR: $ENTRY missing after global install."; exit 1; }
rm -f "$BIN"
cat > "$BIN" <<WRAP
#!/bin/sh
# codegraph-cj (Cangjie CodeGraph fork, source install) — pinned runtime Node:
# system Node 25 is blocked upstream (V8 wasm JIT bug) and <22.5 lacks node:sqlite.
# Regenerated by scripts/install-codegraph-cj.sh; re-run it after Node upgrades.
exec "$RUNTIME_NODE" "$ENTRY" "\$@"
WRAP
chmod +x "$BIN"

echo ""
if command -v codegraph >/dev/null 2>&1 && codegraph --version >/dev/null 2>&1; then
  echo "✓ codegraph (Cangjie fork) installed: $(command -v codegraph) ($(codegraph --version))"
  echo "Next steps:"
  echo "  1. run \`ht init\`  (registers codegraph as the 'codegraph' MCP server in your editors)"
  echo "  2. restart your editor so it loads the MCP server"
  echo "  (project indexes are built automatically by the skills on first use)"
else
  echo "! codegraph is not runnable after install. Make sure your npm global bin dir is on PATH:"
  echo "    npm prefix -g"
  exit 1
fi
