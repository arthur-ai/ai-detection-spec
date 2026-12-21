#!/bin/zsh
# PROBE 2: what runs the agent loop in Raycast Agents -- its own core, or a CLI it launches.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
retry "the raycast-agents cask" brew install --cask raycast-agents || { echo "WARN: cask did not install"; exit 0; }
app="/Applications/Raycast Agents.app"
lib="$app/Contents/Frameworks/libagents_core.dylib"
exe="$app/Contents/MacOS/Raycast Agents"
echo "--- dylib linkage"; otool -L "$lib" | sed 's/^/  /'; otool -L "$exe" | sed 's/^/  exe /'
S=$(mktemp /tmp/rca-str.XXXXXX); strings -n 6 "$lib" > "$S"
E=$(mktemp /tmp/rca-exe.XXXXXX); strings -n 6 "$exe" > "$E"
wc -l "$S" "$E" | sed 's/^/  /'
echo "--- rust crates (registry paths) in dylib"
grep -oE '(registry/src/[^/]+|crates\.io-[a-z0-9]+)/[A-Za-z0-9_-]+-[0-9][0-9.]*[A-Za-z0-9.+-]*' "$S" | sed -E 's#.*/##' | sort -u | tr '\n' ' ' | fold -w 250 | sed 's/^/  crates /'
echo "--- first-party source paths in dylib"
grep -oE '(crates|src|packages)/[A-Za-z0-9_./-]+\.(rs|ts|js)' "$S" | grep -v registry | sort -u | head -200 | sed 's/^/  src /'
for pat in 'api\.anthropic\.com' 'chatgpt\.com/backend-api' 'api\.openai\.com' 'claude-agent-sdk' 'anthropic-ai' 'app-server' 'stream-json' 'output-format' '\.claude/local' 'which claude' 'CLAUDE_CODE' 'CODEX_HOME' 'codex exec' 'claude_code' 'tool_use' 'tool_result' 'computer_20' 'str_replace' 'apply_patch' 'run_shell' '"bash"' 'ripgrep' '/rg' 'mcp' 'oauth/token' 'console\.anthropic' 'raycast\.com/api' 'backend\.raycast' 'sk-ant' 'max_tokens' 'system prompt' 'You are ' 'agent loop' 'subagent' 'worktree' 'deno' 'v8::' 'quickjs' 'boa_' 'bun'; do
  n=$(grep -c -iE -- "$pat" "$S" || true); m=$(grep -c -iE -- "$pat" "$E" || true)
  echo "  count lib=$n exe=$m  $pat"
done
echo "--- samples"
for pat in 'api\.anthropic\.com' 'chatgpt\.com/backend-api|api\.openai\.com' 'claude-agent-sdk|anthropic-ai' 'app-server|stream-json|output-format' '\.claude/|CLAUDE_CODE|CODEX_HOME|\.codex/' 'tool_use|computer_20|str_replace|apply_patch' 'You are ' 'raycast\.com'; do
  echo " [$pat]"
  { grep -iE -- "$pat" "$S"; grep -iE -- "$pat" "$E"; } | cut -c1-220 | sort -u | head -25 | sed 's/^/    /'
done
echo "--- where it looks for CLIs: paths with /bin/ or node_modules"
grep -hoE '[~$A-Za-z_./{}-]*(\.local/bin|/opt/homebrew/bin|/usr/local/bin|node_modules/\.bin|\.npm-global|\.bun/bin|\.volta)[A-Za-z0-9_./-]*' "$S" "$E" | sort -u | head -40 | sed 's/^/  /'
exit 0
