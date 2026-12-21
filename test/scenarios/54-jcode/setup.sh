#!/bin/zsh
# jcode (1jehuang/jcode) through homebrew-core's `jcode`. PROBE: prints what it left, then
# runs the curl installer, jcode.sh/install, and prints what that left.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
retry "jcode" brew install jcode || true
brew list --versions jcode 2>/dev/null | sed 's/^/  /'
echo "--- brew jcode: $(perl -e 'alarm 30; exec @ARGV' "$(brew --prefix)/bin/jcode" --version </dev/null 2>&1 | head -3)"
echo "--- PROBE after brew:"
ls -1d "$HOME"/.*/ "$HOME"/.local/bin/* 2>&1 | sed 's/^/      /'
script=$(mktemp /tmp/jcode-install.XXXXXX)
retry "jcode's install script" curl --retry 3 -fsSLo "$script" https://jcode.sh/install || true
DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 perl -e 'alarm 300; exec @ARGV' bash "$script" </dev/null || echo "WARN: installer exit $?"
rm -f "$script"
echo "--- PROBE after the curl installer:"
ls -la "$HOME/.local/bin/" 2>&1 | sed 's/^/      /'
ls -1d "$HOME"/.*/ 2>&1 | sed 's/^/      /'
find "$HOME/.jcode" -maxdepth 3 2>&1 | head -40 | sed 's/^/      /'
ls -la "$HOME/Library/LaunchAgents" "$HOME/Applications" 2>&1 | sed 's/^/      /'
find "$HOME/Library/Application Support" -maxdepth 2 -iname '*jcode*' 2>&1 | sed 's/^/      /'
find /Applications "$HOME/Applications" -maxdepth 2 -iname '*jcode*' 2>&1 | sed 's/^/      /'
for app in $(find /Applications "$HOME/Applications" "$HOME/.jcode" -maxdepth 4 -name '*.app' -iname '*jcode*' 2>/dev/null); do
  echo "      app $app: $(defaults read "$app/Contents/Info" CFBundleIdentifier 2>&1)"
done
launchctl list 2>/dev/null | grep -i jcode | sed 's/^/      /' || true
ps -axo user,pid,args | grep -i jcode | grep -v grep | sed 's/^/      /' || true
exit 0
