#!/bin/zsh
# Reasonix on macOS: its CLI from the cask `reasonix` in esengine/reasonix, run as
# `reasonix --version`, and Reasonix Studio from the release's dmg, installed and not run.
# 2.61.0, the final release: the repository was archived on 2026-11-12. The values are those
# 130 to 132 read on Linux and Windows; this scenario's first CI run is the first read on
# macOS, as 27's was.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP, so the cask token is a value only while neither homebrew-core nor
# homebrew-cask has a `reasonix`: 22 says why it is asserted this way.
for official in homebrew/core/reasonix homebrew/cask/reasonix; do
  if brew info "$official" >/dev/null 2>&1; then
    echo "FAIL: $official now exists, which the tap cask's value would claim"; exit 1
  fi
done
# Through retry, for 13's reason. Running out WARNs, so the assertion names the missing agent.
retry "the reasonix cask" brew install --cask esengine/reasonix/reasonix || true
# `--version` writes ~/.reasonix, as it did on every Linux image in probe run 47890099262.
echo "--- reasonix: $(perl -e 'alarm 30; exec @ARGV' reasonix --version </dev/null 2>&1 | head -1)"

# PINNED TO studio-v2.61.0, for 131's reason. The appId is io.reasonix.studio: the Windows
# key 132 reads is electron-builder's UUIDv5 of it.
case "$(uname -m)" in arm64) arch=arm64 ;; *) arch=amd64 ;; esac
dmg=$(mktemp /tmp/reasonix-studio.XXXXXX)
if retry "the Reasonix Studio dmg" curl --retry 3 -fsSLo "$dmg" \
     "https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-darwin-$arch.dmg"; then
  # The bundle's name is read off the image rather than assumed, then installed by name.
  mnt=$(mktemp -d /tmp/dmg.XXXXXX)
  app=''
  if hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$dmg" >/dev/null; then
    for a in "$mnt"/*.app; do app=${a:t}; break; done
    hdiutil detach "$mnt" >/dev/null || true
  fi
  if [ -n "$app" ]; then
    install_dmg "$dmg" "$app" || echo "WARN: $app did not install"
  else
    echo "WARN: the Reasonix Studio dmg holds no app"
  fi
else
  echo "WARN: the Reasonix Studio dmg did not download"
fi
rm -f "$dmg"
exit 0
