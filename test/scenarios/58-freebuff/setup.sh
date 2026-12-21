#!/bin/zsh
# Freebuff's desktop app and Codebuff's npm package on macOS, the two names
# 163-linux-freebuff-npm does not install.
#
# The app from the dmg freebuff.com/api/desktop/download/mac-arm64 redirects to, a release
# asset in CodebuffAI/codebuff-community; probe run 50872045049 read com.freebuff.desktop off
# 0.0.212. The vendor's URL rather than the asset's, which names the version. The runners are
# arm64. Not launched: it writes only under ~/Library, which no query reads.
#
# Codebuff through npm `codebuff`, which still installs: 1.0.689, which prints that Codebuff
# was replaced by Freebuff. Not run, for 163's reason.
#
# WARN rather than exit: each value has its own must_contain_text, which names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
DMG=$(mktemp /tmp/freebuff.XXXXXX)
if retry "the Freebuff dmg" curl -fsSL -A "$UA" -o "$DMG" https://freebuff.com/api/desktop/download/mac-arm64; then
  install_dmg "$DMG" Freebuff.app || echo "WARN: the Freebuff dmg did not mount or carried no Freebuff.app"
else
  echo "WARN: the Freebuff dmg did not download"
fi
rm -f "$DMG"
need_node || echo "WARN: node did not install"
retry "npm install -g codebuff" npm install -g --no-fund --no-audit codebuff \
  || echo "WARN: codebuff did not install"
echo "--- npm: $(npm ls -g --depth=0 codebuff 2>&1 | tail -1)"
exit 0
