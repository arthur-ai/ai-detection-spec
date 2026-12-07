#!/bin/zsh
# PROBE: Reasonix's cask (esengine/reasonix tap) and Reasonix Studio's dmg on macOS.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
out=()
note() { out+=("$*"); echo "PROBE $*"; }
note "core reasonix: $(brew info homebrew/core/reasonix 2>&1 | head -1)"
note "cask reasonix (official): $(brew info --cask homebrew/cask/reasonix 2>&1 | head -1)"
retry "tap" brew tap esengine/reasonix || true
retry "cask" brew install --cask esengine/reasonix/reasonix || true
note "brew list cask: $(brew list --cask 2>&1 | tr '\n' ' ')"
note "brew list formula has reasonix: $(brew list --formula 2>&1 | grep -i reason)"
note "which: $(command -v reasonix) -> $(readlink "$(command -v reasonix)" 2>&1)"
note "version: $(perl -e 'alarm 30; exec @ARGV' reasonix --version </dev/null 2>&1 | head -2 | tr '\n' ' ')"
note "dirs after --version: $(ls -1d ~/.*/ 2>&1 | tr '\n' ' ')"
note "doctor: $(perl -e 'alarm 30; exec @ARGV' reasonix doctor </dev/null 2>&1 | head -3 | tr '\n' ' ')"
note "dirs after doctor: $(ls -1d ~/.*/ 2>&1 | tr '\n' ' ')"
case "$(uname -m)" in arm64) a=arm64 ;; *) a=amd64 ;; esac
tag=$(curl --retry 3 -fsS -o /dev/null -w '%{redirect_url}' https://github.com/esengine/DeepSeek-Reasonix/releases/latest | sed -n 's|.*/releases/tag/\(.*\)$|\1|p')
note "latest tag: $tag"
dmg=$(mktemp /tmp/rsx.XXXXXX)
if retry "dmg" curl --retry 3 -fsSLo "$dmg" "https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-darwin-$a.dmg"; then
  mnt=$(mktemp -d /tmp/m.XXXXXX); hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$dmg" >/dev/null
  note "dmg contents: $(ls -1 "$mnt" | tr '\n' ' ')"
  for app in "$mnt"/*.app; do
    note "app $(basename "$app"): $(plutil -extract CFBundleIdentifier raw "$app/Contents/Info.plist") $(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist") exe=$(plutil -extract CFBundleExecutable raw "$app/Contents/Info.plist")"
    note "app MacOS: $(ls -1 "$app/Contents/MacOS" | tr '\n' ' ')"
    ditto "$app" "/Applications/$(basename "$app")"
  done
  hdiutil detach "$mnt" >/dev/null || true
fi
for app in /Applications/*eason*.app; do
  exe=$(plutil -extract CFBundleExecutable raw "$app/Contents/Info.plist")
  "$app/Contents/MacOS/$exe" >/tmp/rsx-app.log 2>&1 &
  pid=$!; sleep 40; kill $pid 2>/dev/null || true; pkill -f "$app" || true
  note "app log: $(head -c 400 /tmp/rsx-app.log | tr '\n' ' ')"
done
note "dirs after app: $(ls -1d ~/.*/ 2>&1 | tr '\n' ' ')"
note "AppSupport: $(ls -1 ~/Library/Application\ Support 2>&1 | grep -i -E 'reason|dev\.' | tr '\n' ' ')"
note "dot reasonix: $(ls -la ~/.reasonix 2>&1 | head -12 | tr '\n' ' ')"
note "claude dir: $(ls -1d ~/.claude 2>&1)"
echo "::warning title=probe 29::${(j:%0A:)out}"
exit 0
