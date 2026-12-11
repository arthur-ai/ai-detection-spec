#!/bin/bash
# Decepticon through its vendor's curl installer (decepticon.red/install, the repository's
# scripts/install.sh), installed and not run:
#
#   ~/.local/bin/decepticon   the launcher, a release binary checked against its checksums
#   ~/.decepticon/            DECEPTICON_HOME: docker-compose.yml, config/litellm.yaml
#
# 36-decepticon's header says why the container runtime is stood in for and the image pull
# skipped. The PyPI package is 72-linux-python-agents'.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true

# THE RELEASE TAG IS READ OFF github.com's releases/latest REDIRECT and handed to the
# installer as VERSION, because its own lookup asks api.github.com unauthenticated, whose
# 60 requests an hour a shared runner's IP can have spent: 98's Maki installer failed that
# way. With VERSION set, the installer makes no API call.
tag="$(curl --retry 3 -fsSL -o /dev/null -w '%{url_effective}' \
  https://github.com/BitterSecurity/Decepticon/releases/latest \
  | sed -n 's#.*/releases/tag/\([A-Za-z0-9._-]*\)$#\1#p')" || tag=""
[ -n "$tag" ] || { echo "FAIL: the latest Decepticon release did not resolve"; exit 1; }
echo "--- Decepticon release: $tag"

# An attempt counts only if it left the launcher; 84 says why.
install_once() {
  try_user "the Decepticon installer" "set -o pipefail; curl --retry 3 -fsSL https://decepticon.red/install \
    | VERSION=$tag DECEPTICON_CONTAINER_RUNTIME=true SKIP_PULL=true bash" \
    && as_user 'test -x ~/.local/bin/decepticon'
}
retry "the Decepticon installer" install_once || true

echo "--- version: $(as_user 'timeout 30 ~/.local/bin/decepticon --version </dev/null' 2>&1 | head -1)"
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ ~/.local/bin/* ~/.decepticon/* 2>&1' | sed 's/^/      /'
