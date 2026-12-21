#!/bin/zsh
# PROBE, not a scenario: Lumo Code's curl installer and its Homebrew tap formula on macOS,
# what each leaves, and the cask `lumo` (Proton's Lumo desktop app) beside them.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
touch ~/.probe-marker; sleep 1
script=$(mktemp /tmp/lumo-install.XXXXXX)
retry "Lumo Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://lumo.protondownload.com/code/latest/install.sh \
  || { rm -f "$script"; echo "FAIL: install.sh did not download"; exit 1; }
retry "Lumo Code's installer" bash -c "perl -e 'alarm 300; exec @ARGV' sh '$script' </dev/null && test -x \"\$HOME/.local/bin/lumo\"" \
  || echo "PROBE: install failed"
rm -f "$script"
echo "--- new under home after install:"
find ~ -mindepth 1 -maxdepth 4 -newer ~/.probe-marker -not -path '*/Library/*' 2>/dev/null | sort; ls -la ~/.local/bin || true
echo "--- version: $(perl -e 'alarm 30; exec @ARGV' "$HOME/.local/bin/lumo" --version </dev/null 2>&1 | head -3)"
echo "--- lumo -p hi (no login):"
perl -e 'alarm 60; exec @ARGV' "$HOME/.local/bin/lumo" -p hi </dev/null 2>&1 | head -20 || true
echo "--- new under home after -p (Library included):"
find ~ -mindepth 1 -maxdepth 4 -newer ~/.probe-marker 2>/dev/null | grep -v -E '/Library/(Caches|Logs)/com.apple|/Library/Metadata' | sort | head -80
need_brew
echo "--- brew: cask and formula named lumo"
brew info --cask lumo 2>&1 | head -8 || true
retry "the protonlumo tap formula" brew install protonlumo/tap/lumo || echo "PROBE: tap formula failed"
retry "the lumo cask" brew install --cask lumo || echo "PROBE: cask failed"
brew list --versions 2>&1 | grep -i lumo || true
brew list --cask --versions 2>&1 | grep -i lumo || true
ls -la "$(brew --prefix)/bin/lumo" 2>&1 || true
ls -d /Applications/Lumo*.app 2>&1 || true
/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' /Applications/Lumo.app/Contents/Info.plist 2>&1 || true
osq=$(command -v osqueryi || ls /usr/local/bin/osqueryi /opt/osquery/lib/osquery.app/Contents/MacOS/osqueryd 2>/dev/null | head -1 || true)
if [ -n "$osq" ]; then
  echo "--- osquery homebrew_packages / apps rows:"
  "$osq" --json "select name, version, type, path from homebrew_packages where name like '%lumo%'" 2>&1 || true
  "$osq" --json "select bundle_identifier, path from apps where path like '%Lumo%'" 2>&1 || true
fi
# Remove the cask and formula again so the scan sees only the curl install.
brew uninstall --cask lumo >/dev/null 2>&1 || true
brew uninstall protonlumo/tap/lumo >/dev/null 2>&1 || true
exit 0
