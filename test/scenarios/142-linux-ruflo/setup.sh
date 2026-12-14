#!/bin/bash
# Ruflo through both its npm names, `ruflo` and `claude-flow`, the name it had until
# 2026-02, by npm -g as root; `--version` is run as the user for the log alone.
# Each package is in must_contain_text, so neither stands in for the other.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# 20 because both packages declare node >=20.0.0.
need_node 20 || echo "WARN: Node 20 did not install"
# claude-flow builds hnswlib-node with node-gyp, which needs make and a C++ compiler; the
# container images ship neither and npm failed there with "not found: make" (probe run
# 48375541853). 96 does the same for its native modules.
case "$(pm)" in
  apt) need_pkgs make g++ || echo "WARN: make and g++ did not install" ;;
  dnf) need_pkgs make gcc-c++ || echo "WARN: make and gcc-c++ did not install" ;;
esac

for pkg in ruflo claude-flow; do
  retry "npm install -g $pkg" try "npm install -g $pkg" \
    sudo_maybe npm install -g --no-fund --no-audit "$pkg" || true
done
echo "--- versions:"
for c in ruflo claude-flow; do
  echo "      $c: $(as_user "timeout 60 $c --version </dev/null" 2>&1 | tail -1)"
done
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ 2>&1' | sed 's/^/      /'
