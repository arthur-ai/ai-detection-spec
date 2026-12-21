#!/bin/bash
# PROBE ONLY, never merged: what Perplexity's CLI installer (releases.perplexity.ai/install.sh)
# writes on macOS, and what `perplexity --version`, `--help` and a one-line prompt write after
# it. Prints a home snapshot before and after each step and what osquery reads. Exits 1 on
# purpose: nothing is asserted yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 8 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-300 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=perplexity-cli probe macOS part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
t() { perl -e 'alarm shift; exec @ARGV' "$@"; }
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
snap() {
  { find "$HOME" -maxdepth 4 \( -name Library -o -name node_modules -o -name .npm -o -name work -o -name hostedtoolcache -o -name .rustup -o -name .cargo -o -name go \) -prune -o -print 2>/dev/null
    ls -1d "$HOME"/Library/Application\ Support/* "$HOME"/Library/Caches/* "$HOME"/Library/Preferences/* "$HOME"/Library/LaunchAgents/* 2>/dev/null; } | sort > "$1"
}
script=$(mktemp /tmp/perplexity-install.XXXXXX)
curl --retry 3 -fsSLo "$script" https://releases.perplexity.ai/install.sh; say "download rc=$?"
say "install.sh: $(wc -c < "$script" | tr -d ' ') bytes, sha256 $(shasum -a 256 "$script" | cut -c1-64), shebang $(head -1 "$script")"
WORK=$(mktemp -d)
snap "$WORK/s0"
out=$(t 300 sh "$script" </dev/null 2>&1); rc=$?
say "install rc=$rc: $(echo "$out" | tail -8 | tr '\n' '|' | cut -c1-290)"
snap "$WORK/s1"
say "new after install: $(comm -13 "$WORK/s0" "$WORK/s1" | sed "s#^$HOME#~#" | tr '\n' ' ' | cut -c1-290)"
P="$HOME/.local/bin/perplexity"
if [ -e "$P" ] || [ -L "$P" ]; then
  say "== $P: $(ls -la "$P" | cut -c1-200)"
  tgt=$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$P")
  say "   realpath: $tgt  file: $(file -b "$tgt" | cut -c1-120)"
  codesign -dv --verbose=2 "$tgt" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | sed 's/^/   codesign /' | tee -a "$LOG"
fi
PATH="$HOME/.local/bin:$PATH"
say "which perplexity: $(command -v perplexity)"
for v in --version --help; do
  out=$(t 30 perplexity $v </dev/null 2>&1); rc=$?
  say "perplexity $v rc=$rc: $(echo "$out" | head -12 | tr '\n' '|' | cut -c1-290)"
done
snap "$WORK/s2"
say "new after --version/--help: $(comm -13 "$WORK/s1" "$WORK/s2" | sed "s#^$HOME#~#" | tr '\n' ' ' | cut -c1-290)"
out=$(t 60 perplexity -p hi </dev/null 2>&1); rc=$?
say "perplexity -p hi rc=$rc: $(echo "$out" | head -6 | tr '\n' '|' | cut -c1-290)"
snap "$WORK/s3"
say "new after -p hi: $(comm -13 "$WORK/s2" "$WORK/s3" | sed "s#^$HOME#~#" | tr '\n' ' ' | cut -c1-290)"
for f in .zshrc .zprofile .bashrc .bash_profile .profile; do
  [ -f "$HOME/$f" ] && say "$f tail: $(tail -3 "$HOME/$f" | tr '\n' '|' | cut -c1-200)"
done
if [ -x /usr/local/bin/osqueryi ]; then
  say "osquery file ~/.%: $(sudo /usr/local/bin/osqueryi --json "select path, type from file where path like '$HOME/.%' and lower(path) like '%perplex%';" 2>&1 | tr -d '\n ' | cut -c1-290)"
  say "osquery file ~/.local/bin: $(sudo /usr/local/bin/osqueryi --json "select path, type, symlink from file where path like '$HOME/.local/bin/%';" 2>&1 | tr -d '\n ' | cut -c1-290)"
  say "osquery apps/brew: $(sudo /usr/local/bin/osqueryi --json "select bundle_identifier from apps where lower(path) like '%perplex%';" 2>&1 | tr -d '\n ' | cut -c1-200)"
fi
pkill -f "$HOME/.local/bin/perplexity" 2>/dev/null
rm -f "$script"
exit 1
