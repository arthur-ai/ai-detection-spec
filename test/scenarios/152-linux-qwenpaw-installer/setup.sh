#!/bin/bash
# QwenPaw (Alibaba AgentScope) through its curl installer, qwenpaw.agentscope.io/install.sh,
# the command its README gives, run with bash as the scenario user.
#
# install.sh fetches uv into ~/.local/bin when none is on PATH, has uv make a Python 3.12
# venv at ~/.qwenpaw/venv, installs PyPI's `qwenpaw` into it and writes a wrapper to
# ~/.qwenpaw/bin/qwenpaw. That venv is hidden from the projects walk and is no tool
# directory, so ~/.qwenpaw is the only witness here. Nothing is run beyond what the installer
# runs itself (`qwenpaw --help`): `qwenpaw init --defaults` would send install telemetry.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# uv's own installer unpacks a tarball, and the minimal dnf images can lack tar and gzip.
if [ "$(pm)" = dnf ]; then need_pkgs tar gzip || true; fi

script=$(mktemp /tmp/qwenpaw-install.XXXXXX)
retry "QwenPaw's install.sh" curl --retry 3 -fsSLo "$script" \
  https://qwenpaw.agentscope.io/install.sh \
  || { rm -f "$script"; echo "FAIL: QwenPaw's install.sh did not download"; exit 1; }
chmod 644 "$script"
# RUNNING OUT EXITS 1, not WARN: install.sh creates ~/.qwenpaw/venv before the package
# installs, so a failed run leaves this scenario's only witness.
retry "QwenPaw's installer" try_user "QwenPaw's installer" \
  "QWENPAW_TELEMETRY_DISABLED=1 timeout 900 bash $script </dev/null && ~/.qwenpaw/venv/bin/python -I -c 'import qwenpaw'" \
  || { rm -f "$script"; echo "FAIL: QwenPaw did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user '~/.qwenpaw/venv/bin/pip show qwenpaw </dev/null' 2>&1 | grep -i '^version')"
home="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
echo "--- what ~/.qwenpaw holds:"
as_user_ls "$home/.qwenpaw" | sed 's/^/      /'
echo "--- its siblings: $(as_user_ls -a "$home" | grep -i paw | tr '\n' ' ')"
exit 0
