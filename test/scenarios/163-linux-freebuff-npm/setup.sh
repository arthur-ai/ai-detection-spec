#!/bin/bash
# PROBE ONLY, never merged: what npm `freebuff` (Codebuff's successor) installs, and what
# `freebuff --version`, `--help` and a one-line prompt write in the home directory.
# Exits 1 on purpose: there is nothing to assert yet.
set -u
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
say() { echo "PROBE $*"; }
need_curl
need_user
need_node 22 || say "Node 22 did not install"
say "node $(node -v 2>&1) npm $(npm -v 2>&1) on $(. /etc/os-release; echo "$ID $VERSION_ID") $(uname -m)"
snap() { as_user 'find "$HOME" -maxdepth 3 -not -path "*/.npm/_cacache/*" 2>/dev/null | sort'; }
b=$(mktemp); snap > "$b"
for pkg in freebuff codebuff; do
  retry "npm install -g $pkg" try "npm install -g $pkg" sudo_maybe npm install -g --no-fund --no-audit "$pkg" || say "$pkg did not install"
done
say "npm ls -g: $(npm ls -g --depth=0 2>&1 | tr '\n' ' ')"
say "npm root -g: $(npm root -g)"
for c in freebuff codebuff cb; do say "which $c: $(command -v $c) -> $(readlink -f "$(command -v $c)" 2>/dev/null)"; done
a=$(mktemp); snap > "$a"; say "home after install: $(comm -13 "$b" "$a" | tr '\n' ' ')"
step() {
  local label="$1"; shift
  local before after; before=$(mktemp); snap > "$before"
  say "== $label"
  as_user "$* </dev/null" 2>&1 | tail -25 | sed 's/^/PROBE   | /'
  after=$(mktemp); snap > "$after"
  say "home after $label: $(comm -13 "$before" "$after" | tr '\n' ' ' | cut -c1-1500)"
}
step "freebuff --version" "timeout 180 freebuff --version"
step "freebuff --help" "timeout 120 freebuff --help"
step "freebuff -p hi" "timeout 90 freebuff -p 'say hi'"
step "codebuff --version" "timeout 120 codebuff --version"
as_user 'for d in "$HOME"/.config/* "$HOME"/.freebuff* "$HOME"/.codebuff* "$HOME"/.manicode*; do [ -e "$d" ] && echo "PROBE dir $d: $(ls -A "$d" 2>&1 | head -20 | tr "\n" " ")"; done'
exit 1
