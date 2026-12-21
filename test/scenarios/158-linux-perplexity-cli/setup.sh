#!/bin/bash
# PROBE ONLY, never merged: what Perplexity's CLI installer (releases.perplexity.ai/install.sh)
# writes on Linux, and what `perplexity --version`, `--help` and a one-line prompt write after
# it. Prints the script's paths, a home snapshot before and after each step, and what osquery
# reads. Exits 1 on purpose: nothing is asserted yet.
set -u
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 10 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-300 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=perplexity-cli probe linux part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
need_curl
need_user
need_pkgs tar gzip unzip file openssl diffutils || true
. /etc/os-release 2>/dev/null
say "runner: ${ID:-?}-${VERSION_ID:-?} $(uname -m)"
H="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
snap() { sudo_maybe find "$H" -maxdepth 4 \( -name node_modules -o -name .npm \) -prune -o -print 2>/dev/null | sort > "$1"; }
script=$(mktemp /tmp/perplexity-install.XXXXXX)
curl --retry 3 -fsSLo "$script" https://releases.perplexity.ai/install.sh; say "download rc=$?"
chmod 644 "$script"
say "install.sh: $(wc -c < "$script") bytes, sha256 $(sha256sum "$script" | cut -c1-64), shebang $(head -1 "$script")"
say "install.sh paths: $(grep -o -E '(\$HOME|\$\{HOME\}|~|XDG_[A-Z_]*|INSTALL[A-Z_]*|PERPLEXITY[A-Z_]*)[A-Za-z0-9_./{}:-]*' "$script" | sort -u | tr '\n' ' ' | cut -c1-290)"
say "install.sh urls: $(grep -o -E 'https?://[A-Za-z0-9./_${}-]+' "$script" | sort -u | tr '\n' ' ' | cut -c1-290)"
snap /tmp/pp-s0
out=$(as_user "timeout 300 sh $script </dev/null" 2>&1); rc=$?
say "install rc=$rc: $(echo "$out" | tail -8 | tr '\n' '|' | cut -c1-290)"
snap /tmp/pp-s1
say "new after install: $(comm -13 /tmp/pp-s0 /tmp/pp-s1 | sed "s#^$H#~#" | tr '\n' ' ' | cut -c1-290)"
for p in "$H/.local/bin/perplexity" "$H/.local/bin/pplx"; do
  [ -e "$p" ] || [ -L "$p" ] || continue
  say "== $p: $(sudo_maybe ls -la "$p" | cut -c1-200)"
  t=$(sudo_maybe readlink -f "$p"); say "   readlink -f: $t  file: $(sudo_maybe file -b "$t" | cut -c1-120)  size: $(sudo_maybe wc -c < "$t" 2>/dev/null)"
  say "   head: $(sudo_maybe head -c 300 "$p" | tr -c '[:print:]' '.' | cut -c1-200)"
done
for v in --version --help; do
  out=$(as_user "timeout 30 perplexity $v </dev/null" 2>&1); rc=$?
  say "perplexity $v rc=$rc: $(echo "$out" | head -12 | tr '\n' '|' | cut -c1-290)"
done
full=$(as_user "timeout 30 perplexity --help </dev/null" 2>&1)
printf '%s\n' "$full" | sed 's/^/HELP| /' | tee -a "$LOG"
for c in $(printf '%s\n' "$full" | sed -n 's/^  \([a-z][a-z-]*\)  .*/\1/p' | grep -v '^help$'); do
  out=$(as_user "timeout 20 perplexity $c --help </dev/null" 2>&1)
  printf '%s\n' "$out" | head -25 | sed "s/^/HELP $c| /" | tee -a "$LOG"
done
snap /tmp/pp-s2
say "new after --version/--help: $(comm -13 /tmp/pp-s1 /tmp/pp-s2 | sed "s#^$H#~#" | tr '\n' ' ' | cut -c1-290)"
out=$(as_user "timeout 60 perplexity -p hi </dev/null" 2>&1); rc=$?
say "perplexity -p hi rc=$rc: $(echo "$out" | head -6 | tr '\n' '|' | cut -c1-290)"
snap /tmp/pp-s3
say "new after -p hi: $(comm -13 /tmp/pp-s2 /tmp/pp-s3 | sed "s#^$H#~#" | tr '\n' ' ' | cut -c1-290)"
for rc in .bashrc .profile .zshrc .bash_profile; do
  sudo_maybe test -f "$H/$rc" && say "$rc tail: $(sudo_maybe tail -3 "$H/$rc" | tr '\n' '|' | cut -c1-200)"
done
if command -v osqueryi >/dev/null 2>&1; then
  say "osquery file ~/.%: $(sudo_maybe osqueryi --json "select path, type from file where path like '$H/.%' and lower(path) like '%perplex%';" 2>&1 | tr -d '\n ' | cut -c1-290)"
  say "osquery file ~/.local/bin: $(sudo_maybe osqueryi --json "select path, type, symlink from file where path like '$H/.local/bin/%';" 2>&1 | tr -d '\n ' | cut -c1-290)"
  say "osquery file ~/.local/share: $(sudo_maybe osqueryi --json "select path from file where path like '$H/.local/share/%' or path like '$H/.config/%';" 2>&1 | tr -d '\n ' | cut -c1-290)"
fi
rm -f "$script"
exit 1
