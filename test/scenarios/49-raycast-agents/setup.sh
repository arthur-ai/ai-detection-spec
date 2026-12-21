#!/bin/zsh
# PROBE: read what the raycast-agents cask installs, and what a start writes. Not a scenario
# to merge.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
echo "--- macOS $(sw_vers -productVersion) $(uname -m)"
brew info --cask raycast-agents 2>&1 | sed 's/^/  info /' || true
brew cat --cask raycast-agents 2>&1 | sed 's/^/  cask /' || true
brew info homebrew/core/raycast-agents >/dev/null 2>&1 && echo "NOTE: homebrew/core/raycast-agents exists" || echo "no core formula raycast-agents"
snap() { { ls -a "$HOME"; ls -a "$HOME/.config" 2>/dev/null | sed 's|^|.config/|'; ls -a "$HOME/Library/Application Support" | sed 's|^|AppSupport/|'; ls -a "$HOME/Library/Caches" | sed 's|^|Caches/|'; ls -a "$HOME/Library/Preferences" | sed 's|^|Prefs/|'; ls -a "$HOME/Library/Containers" 2>/dev/null | sed 's|^|Containers/|'; ls -a "$HOME/Library/LaunchAgents" 2>/dev/null | sed 's|^|LaunchAgents/|'; ls -a /Library/LaunchDaemons | sed 's|^|LaunchDaemons/|'; ls -a /usr/local/bin /opt/homebrew/bin 2>/dev/null | sed 's|^|bin/|'; } | sort -u; }
snap > /tmp/before.txt
retry "the raycast-agents cask" brew install --cask raycast-agents || { echo "WARN: cask did not install"; exit 0; }
snap > /tmp/after-install.txt
echo "--- new after install:"; comm -13 /tmp/before.txt /tmp/after-install.txt | sed 's/^/  /'
ls -d /Applications/*.app | sed 's/^/  app /'
app=""
for a in /Applications/*Raycast*Agent*.app /Applications/*Agents*.app; do app="$a"; break; done
[ -n "$app" ] || { echo "WARN: no app found"; exit 0; }
echo "--- app: $app"
plutil -p "$app/Contents/Info.plist" | sed 's/^/  plist /'
echo "--- codesign"; codesign -dv "$app" 2>&1 | sed 's/^/  /' || true
echo "--- size"; du -sh "$app" | sed 's/^/  /'
echo "--- tree (depth 4)"; find "$app/Contents" -maxdepth 4 | sed "s|$app/||" | head -400 | sed 's/^/  /'
echo "--- executables in bundle"; find "$app/Contents" -type f -perm -111 -size +100k | sed "s|$app/||" | head -200 | while read f; do echo "  $f $(du -h "$app/$f" | cut -f1) $(file -b "$app/$f" | cut -c1-60)"; done
echo "--- interesting names"; find "$app" -iname '*claude*' -o -iname '*codex*' -o -iname '*agent-sdk*' -o -iname 'node' -o -iname 'bun' -o -iname '*anthropic*' -o -iname '*openai*' -o -iname '*.asar' | sed "s|$app/||" | head -100 | sed 's/^/  /'
for asar in "$app"/Contents/Resources/*.asar; do
  echo "--- asar $asar"
  npx -y @electron/asar@3.2.17 list "$asar" 2>/dev/null | grep -E '^/node_modules/[^/]+(/[^/]+)?$' | grep -iE 'anthropic|openai|claude|codex|agent|ai-sdk|^/node_modules/ai$|mcp' | head -60 | sed 's/^/  /'
  npx -y @electron/asar@3.2.17 list "$asar" 2>/dev/null | grep -E '^/node_modules/@?[^/]+$' | head -400 | tr '\n' ' ' | fold -w 200 | sed 's/^/  mods /'
done
echo "--- strings hints in main binary"
exe=$(plutil -extract CFBundleExecutable raw "$app/Contents/Info.plist")
strings "$app/Contents/MacOS/$exe" 2>/dev/null | grep -iE 'claude|codex|anthropic|agent-sdk|api\.openai|computer.use|\.config/raycast|raycast-agents' | sort -u | head -60 | sed 's/^/  str /'
echo "--- starting $app/Contents/MacOS/$exe"
log=$(mktemp /tmp/rca-launch.XXXXXX)
"$app/Contents/MacOS/$exe" >"$log" 2>&1 &
pid=$!
sleep 60
ps -axo pid,ppid,command | grep -i -E 'raycast|agents' | grep -v grep | cut -c1-250 | sed 's/^/  ps /'
pkill -f "$app/Contents/" 2>/dev/null || true; sleep 3; pkill -9 -f "$app/Contents/" 2>/dev/null || true
snap > /tmp/after-launch.txt
echo "--- new after launch:"; comm -13 /tmp/after-install.txt /tmp/after-launch.txt | sed 's/^/  /'
for d in "$HOME/.config/raycast-agents" "$HOME/.raycast-agents" "$HOME/Library/Application Support/"*aycast*; do
  [ -e "$d" ] && { echo "--- contents $d"; find "$d" -maxdepth 3 | head -60 | sed 's/^/  /'; }
done
echo "--- launch log"; tail -40 "$log" | sed 's/^/  /'
exit 0
