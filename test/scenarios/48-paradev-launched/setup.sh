#!/bin/zsh
# Paradev on macOS, STARTED: the cask `paradev`, then its app's own executable, run in the
# background until ~/.paradev appears and stopped. The desktop app's main process creates
# that directory, its app home, when it starts, before any sign-in. Started by the
# executable rather than `open`, so no Gatekeeper prompt stands between the launch and the
# main process. 47 holds the cask and the bundle id with the app not run.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
retry "the paradev cask" brew install --cask paradev || true
app=/Applications/Paradev.app
exe=$(plutil -extract CFBundleExecutable raw "$app/Contents/Info.plist" 2>/dev/null || true)
if [ -z "$exe" ] || [ ! -x "$app/Contents/MacOS/$exe" ]; then
  echo "WARN: $app did not install, so nothing can start it"; exit 0
fi
echo "--- starting $app/Contents/MacOS/$exe"
log=$(mktemp /tmp/paradev-launch.XXXXXX)
"$app/Contents/MacOS/$exe" >"$log" 2>&1 &
pid=$!
for n in $(seq 1 60); do
  [ -d "$HOME/.paradev" ] && break
  kill -0 "$pid" 2>/dev/null || break
  sleep 2
done
# Stopped before the query, as every launched app here is: what is asserted is the
# directory the start left, not a running process.
pkill -f "$app/Contents/" 2>/dev/null || true
sleep 3
pkill -9 -f "$app/Contents/" 2>/dev/null || true
if [ -d "$HOME/.paradev" ]; then
  echo "--- ~/.paradev after the start:"
  ls -la "$HOME/.paradev" | sed 's/^/      /'
else
  echo "WARN: the app left no ~/.paradev. Its output:"
  tail -30 "$log" | sed 's/^/      /'
fi
rm -f "$log"
exit 0
