#!/bin/bash
# PROBE ONLY, never merged: what OpenWorker, Capy and Qoder serve on Linux. Lists release
# assets and update feeds, installs a .deb or .rpm where one exists, unpacks a tarball to read
# its layout, and prints what osquery reads. Every line is also joined into ::warning
# annotations. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe Linux $(uname -m) part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
arch=$(dpkg --print-architecture)
say "runner: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m)"
WORK=$(mktemp -d)
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk0"

# --- fourth pass: what Capy's app ships, to decide whether it runs its own agent -------------
case "$arch" in amd64) p=capy-0.11.1-amd64.deb ;; arm64) p=capy-0.11.1-arm64.deb ;; esac
f="$WORK/$p"; curl -sSL --retry 2 --max-time 900 -o "$f" "https://downloads.capy.ai/stable/$p"
x=$(mktemp -d); dpkg-deb -x "$f" "$x"
say "resources: $(ls "$x/opt/Capy/resources" | tr '\n' ' ')"
a=$(mktemp -d); npx -y @electron/asar@3.2.17 extract "$x/opt/Capy/resources/app.asar" "$a" >/dev/null 2>&1
say "asar top: $(ls "$a" | tr '\n' ' ' | cut -c1-200)"
say "package.json: $(python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("name"), d.get("description"), sorted((d.get("dependencies") or {}).keys()))' "$a/package.json" 2>&1 | cut -c1-900)"
say "node_modules: $(ls "$a/node_modules" 2>/dev/null | tr '\n' ' ' | cut -c1-900)"
for w in 'claude-agent-sdk' '@anthropic-ai' '@openai/codex' 'codex' 'claude code' 'Captain' 'run_command' 'execute_command' 'edit_file' 'write_file' 'tool_use' 'function_call' 'apply_patch' 'api.capy.ai' 'localAgent' 'local agent' 'worktree' 'opencode' 'gemini-cli'; do
  say "  grep -ril '$w': $(grep -r -i -l -F "$w" "$a" "$x/opt/Capy/resources" 2>/dev/null | grep -v node_modules/ | wc -l) files outside node_modules; e.g. $(grep -r -i -o -h -F -m1 "$w" "$a" 2>/dev/null | head -1)"
done
say "binaries in resources: $(find "$x/opt/Capy/resources" -type f -perm -u+x | sed "s|$x||" | head -10 | tr '\n' ' ')"
for b in $(find "$x/opt/Capy/resources" -type f -perm -u+x | head -3); do say "  $(basename "$b"): $(file -b "$b" | cut -c1-60); strings: $(strings "$b" | grep -i -E 'agent|tool|claude|codex|anthropic' | sort -u | head -8 | tr '\n' ' ' | cut -c1-300)"; done
# --- what landed --------------------------------------------------------------------------------
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk1"
say "new .desktop: $(comm -13 "$WORK/desk0" "$WORK/desk1" | tr '\n' ' ')"
say "osquery deb: $(sudo osqueryi --json "select name, version from deb_packages where name like '%capy%' or name like '%openworker%' or name like '%qoder%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
exit 1
