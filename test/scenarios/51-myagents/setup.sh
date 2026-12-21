#!/bin/zsh
# MyAgents on macOS, STARTED: the cask `myagents` in homebrew-cask, then its app's own
# executable, run in the background until ~/.myagents appears, and stopped. The app is a
# Tauri bundle whose identifier is the bundle id; its Rust side writes its data directory,
# ~/.myagents, at start, before any sign-in or model key. Started by the executable rather
# than `open`, for 48-paradev-launched's reason: no Gatekeeper prompt stands between the
# launch and the process. One scenario holds all three values, so expected.json names each.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP, so the cask token is a value only while homebrew-core has no formula
# of that name: 22 says why it is asserted this way.
if brew info homebrew/core/myagents >/dev/null 2>&1; then
  echo "FAIL: homebrew/core/myagents now exists, which the cask's value would claim"; exit 1
fi
# Through retry, for 13's reason. Running out WARNs, so the assertion names the missing agent.
retry "the myagents cask" brew install --cask myagents || true
app=/Applications/MyAgents.app
# What the install wrote, read off the bundle rather than assumed.
for key in CFBundleIdentifier CFBundleShortVersionString CFBundleExecutable; do
  plutil -extract "$key" raw "$app/Contents/Info.plist" 2>&1 | sed "s/^/  $key /"
done
exe=$(plutil -extract CFBundleExecutable raw "$app/Contents/Info.plist" 2>/dev/null || true)
if [ -z "$exe" ] || [ ! -x "$app/Contents/MacOS/$exe" ]; then
  echo "WARN: $app did not install, so nothing can start it"; exit 0
fi
echo "--- starting $app/Contents/MacOS/$exe"
log=$(mktemp /tmp/myagents-launch.XXXXXX)
"$app/Contents/MacOS/$exe" >"$log" 2>&1 &
pid=$!
for n in $(seq 1 60); do
  [ -d "$HOME/.myagents" ] && break
  kill -0 "$pid" 2>/dev/null || break
  sleep 2
done
# Stopped before the query, as every launched app here is: what is asserted is the
# directory the start left, not a running process. The app starts sidecars from its bundle.
pkill -f "$app/Contents/" 2>/dev/null || true
sleep 3
pkill -9 -f "$app/Contents/" 2>/dev/null || true
if [ -d "$HOME/.myagents" ]; then
  echo "--- ~/.myagents after the start:"
  ls -la "$HOME/.myagents" | sed 's/^/      /'
else
  echo "WARN: the app left no ~/.myagents. Its output:"
  tail -30 "$log" | sed 's/^/      /'
fi
# What else the start wrote in the home, so a directory another entry claims is named here.
ls -d "$HOME"/.[a-z]* 2>/dev/null | sed 's/^/  home: /'
rm -f "$log"
exit 0
