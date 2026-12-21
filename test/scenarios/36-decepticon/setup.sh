#!/bin/zsh
# Decepticon through its vendor's curl installer (decepticon.red/install), on macOS,
# installed and not run: ~/.local/bin/decepticon, its launcher, and ~/.decepticon, its
# DECEPTICON_HOME. The Linux twin is 140-linux-decepticon, the Windows one 141.
#
# THE CONTAINER RUNTIME IS STOOD IN FOR, AND THE IMAGE PULL SKIPPED. The installer refuses
# to run unless `<runtime> info` succeeds, then uses the runtime only to pull the service
# images, which SKIP_PULL=true, its own switch, leaves for `decepticon update`. A hosted
# macOS runner has no Docker, and the Linux containers have no daemon, so the installer's
# own override, DECEPTICON_CONTAINER_RUNTIME (meant for nerdctl), names `true`. What it
# writes is the same either way. Rejected: Docker for real, which these runners cannot
# host and whose images, a Kali sandbox among them, run to gigabytes.
#
# THE RELEASE TAG COMES FROM github.com's REDIRECT, as VERSION; 140 says why.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
tag=$(curl --retry 3 -fsS -o /dev/null -w '%{redirect_url}' \
  https://github.com/BitterSecurity/Decepticon/releases/latest \
  | sed -n 's|.*/releases/tag/\([A-Za-z0-9._-]*\)$|\1|p')
[ -n "$tag" ] || { echo "FAIL: the latest Decepticon release did not resolve"; exit 1; }
echo "--- Decepticon release: $tag"

# An attempt counts only if it left the launcher; 84 says why.
install_once() {
  ( set -o pipefail; curl --retry 3 -fsSL https://decepticon.red/install \
      | VERSION=$tag DECEPTICON_CONTAINER_RUNTIME=true SKIP_PULL=true bash ) \
    && test -x "$HOME/.local/bin/decepticon"
}
retry "the Decepticon installer" install_once || echo "WARN: the Decepticon installer did not leave its launcher"

# perl's alarm, because macOS ships no `timeout`.
echo "--- version: $(perl -e 'alarm 30; exec @ARGV' "$HOME/.local/bin/decepticon" --version </dev/null 2>&1 | head -1)"
echo "--- what landed in the home:"
ls -1d "$HOME"/.*/ "$HOME"/.local/bin/* "$HOME"/.decepticon/* 2>&1 | sed 's/^/      /'
exit 0
