#!/bin/zsh
# jcode (1jehuang/jcode) on macOS through both of its routes: homebrew-core's `jcode`, then
# its curl installer, jcode.sh/install. Read off probe run 50871615909 on 2026-12-21, v1.11.7
# on macos-26 and macos-15, arm64:
#
#   brew          the bottle, /opt/homebrew/bin/jcode, which reports v1.11.7-dev
#   jcode.sh      ~/.local/bin/jcode, linked to ~/.jcode/builds/stable/jcode, and a LaunchAgent,
#                 ~/Library/LaunchAgents/com.jcode.hotkey.plist, which `jcode setup-hotkey`
#                 writes and loads: launchctl listed com.jcode.hotkey, its process running
#                 `jcode setup-hotkey --listen-macos-hotkey`
#
# ONE HOST FOR BOTH ROUTES, so must_find alone would pass with any one value wrong.
# expected.json holds each value's row instead, as 120 holds Craft Agents' three, and
# test/test_matcher.py holds each value to jcode.
#
# DO_NOT_TRACK and JCODE_NO_TELEMETRY: 161 says why.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# Through retry, for 13's reason. Running out WARNs, so the assertion names the missing row.
retry "jcode" brew install jcode || true
brew list --versions jcode 2>/dev/null | sed 's/^/  /'
script=$(mktemp /tmp/jcode-install.XXXXXX)
if retry "jcode's install script" curl --retry 3 -fsSLo "$script" https://jcode.sh/install; then
  # Judged by what it should leave and stopped after 300s, as 31's installer is.
  retry "the jcode installer" bash -c "DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 perl -e 'alarm 300; exec @ARGV' bash '$script' </dev/null && test -e \"\$HOME/.local/bin/jcode\"" \
    || echo "WARN: jcode's installer did not install"
fi
rm -f "$script"
echo "--- what each route left:"
ls -l "$(brew --prefix)/bin/jcode" "$HOME/.local/bin/jcode" "$HOME/Library/LaunchAgents/com.jcode.hotkey.plist" 2>&1 | sed 's/^/      /'
launchctl list 2>/dev/null | grep -i jcode | sed 's/^/      /' || true
exit 0
