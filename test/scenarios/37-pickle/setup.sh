#!/bin/zsh
# PICKLE through its cask, pickle-app. Never launched: the bundle id and the cask are what is
# asserted. The cask is arm64 only and needs macOS 15 (`depends_on arch: :arm64`,
# `macos: :sequoia`), so an Intel guest SKIPs rather than reading as a missing install.
#
# WARN rather than exit: the assertion names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
if [ "$(uname -m)" != arm64 ]; then
  echo "SKIP: cask pickle-app ships for arm64 only, and this guest is $(uname -m)"
  exit 3
fi
need_brew
# FRESH METADATA, as 13 does: the cask was added on 2026-12-10, after the runner image.
brew update >/dev/null 2>&1 || echo "WARN: brew update failed; cask metadata may be stale"
retry pickle-app brew install --cask pickle-app || echo "WARN: the pickle-app cask failed"
