#!/bin/zsh
# PROBE ONLY, never merged: what npm `freebuff` installs on macOS and writes on first run,
# and whether freebuff.com links a desktop app download.
# Exits 1 on purpose: there is nothing to assert yet.
set -u
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
say() { echo "PROBE $*"; }
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
need_node || say "node did not install"
say "node $(node -v 2>&1) npm $(npm -v 2>&1) macOS $(sw_vers -productVersion) $(uname -m)"
snap() { { find "$HOME" -maxdepth 3 -not -path "*/Library/*" -not -path "*/.npm/_cacache/*" 2>/dev/null; ls -1A "$HOME/Library/Application Support" "$HOME/Library/Preferences" "$HOME/Library/LaunchAgents" 2>/dev/null; } | sort; }
b=$(mktemp); snap > "$b"
retry "npm install -g freebuff" npm install -g --no-fund --no-audit freebuff || say "freebuff did not install"
say "npm root -g: $(npm root -g); npm ls -g: $(npm ls -g --depth=0 2>&1 | tr '\n' ' ')"
say "which freebuff: $(command -v freebuff)"
a=$(mktemp); snap > "$a"; say "home after install: $(comm -13 "$b" "$a" | tr '\n' ' ')"
for args in "--version" "--help" "-p hi"; do
  before=$(mktemp); snap > "$before"
  say "== freebuff $args"
  perl -e 'alarm 120; exec @ARGV' freebuff ${=args} </dev/null 2>&1 | tail -20 | sed 's/^/PROBE   | /'
  after=$(mktemp); snap > "$after"
  say "home after $args: $(comm -13 "$before" "$after" | tr '\n' ' ' | cut -c1-1500)"
done
for d in "$HOME"/.config/*(N) "$HOME"/.freebuff*(N) "$HOME"/.manicode*(N); do [ -e "$d" ] && say "dir $d: $(ls -A "$d" 2>&1 | head -20 | tr '\n' ' ')"; done
for u in https://freebuff.com https://freebuff.com/download https://www.freebuff.com/desktop; do
  p=$(mktemp); code=$(curl -sSL -A "$UA" --max-time 60 -o "$p" -w '%{http_code}' "$u" 2>&1)
  say "GET $u -> $code, links: $(grep -o -E 'https?://[^"'"'"' <>)\\]+\.(dmg|zip|exe|msi|AppImage|deb|rpm)' "$p" | sort -u | tr '\n' ' ' | cut -c1-600)"
  say "  download-ish: $(grep -o -i -E '"[^"]*(download|desktop|releases)[^"]*"' "$p" | sort -u | head -20 | tr '\n' ' ' | cut -c1-600)"
done
exit 1
