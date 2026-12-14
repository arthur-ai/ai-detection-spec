#!/bin/zsh
# MiniMax Code's desktop app on macOS, from the arm64 dmg its electron-builder feed names,
# file.cdn.minimax.io/public/minimax-agent-prod/release/latest-mac.yml. The feed is read at
# run time, so a new release is installed without an edit here and a moved file shows up as
# a WARN naming the feed. Read off probe run 49363289264 on macos-15 on 2026-12-14: 3.1.26,
# /Applications/MiniMax Code.app, bundle id com.minimax.agent, team 6A268D27Y7.
#
# NEVER LAUNCHED: the first launch writes ~/.minimax and ~/.mavis (the probe), so the
# bundle id stays the only witness. WARN rather than exit: the assertion names what is
# missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"

BASE=https://file.cdn.minimax.io/public/minimax-agent-prod/release
FEED=$(mktemp /tmp/minimax-feed.XXXXXX)
DMG=$(mktemp /tmp/minimax-code.XXXXXX)
# The feed's url values are file names with spaces, relative to BASE.
NAME=""
if retry "MiniMax Code's latest-mac.yml" curl -fsSL -o "$FEED" "$BASE/latest-mac.yml"; then
  NAME=$(grep -E 'url:.*-arm64\.dmg' "$FEED" | head -1 | sed -E 's/^.*url:[[:space:]]*//' | tr -d "'\"")
fi
if [ -z "$NAME" ]; then
  echo "WARN: latest-mac.yml named no arm64 dmg, so MiniMax Code was not installed:" \
    "$(wc -c < "$FEED" 2>/dev/null) bytes"
elif ! retry "the MiniMax Code dmg" curl -fsSL -o "$DMG" "$BASE/${NAME// /%20}"; then
  echo "WARN: the MiniMax Code dmg download failed ($NAME)"
else
  install_dmg "$DMG" "MiniMax Code.app" || echo "WARN: the MiniMax Code dmg did not mount or carried no MiniMax Code.app"
fi
rm -f "$FEED" "$DMG"
