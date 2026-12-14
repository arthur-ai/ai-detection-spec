#!/bin/bash
# nanobot (HKUDS) through its curl installer, raw.githubusercontent.com/HKUDS/nanobot/main/
# scripts/install.sh, run as the scenario user, then `nanobot onboard`.
#
# With no uv or pipx install of nanobot-ai present, install.sh makes a venv at ~/.nanobot/venv,
# pip-installs nanobot-ai into it and writes a launcher to ~/.local/bin/nanobot. The venv is
# hidden from the projects walk and is no tool directory, and the catalog declines the
# launcher's name, so ~/.nanobot is the only witness here. NANOBOT_SKIP_WIZARD=1 skips the
# wizard it would otherwise start; `nanobot onboard` is its non-interactive setup, which needs
# no credentials and writes config.json and workspace/ into the same directory.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# install.sh needs Python 3.11 or newer with venv and ensurepip. The apt family splits venv
# into python3-venv; Rocky 9 and Amazon Linux 2023 ship 3.9 as python3 and 3.11 beside it.
case "$(pm)" in
  apt) need_pkgs python3 python3-venv || true ;;
  dnf) need_pkgs python3 || true ;;
esac
py=python3
if ! as_user 'python3 -c "import sys; raise SystemExit(sys.version_info < (3, 11))"'; then
  need_pkgs python3.11 python3.11-pip || true
  py=python3.11
fi
echo "--- Python: $(as_user "$py --version" 2>&1)"

script=$(mktemp /tmp/nanobot-install.XXXXXX)
retry "nanobot's install.sh" curl --retry 3 -fsSLo "$script" \
  https://raw.githubusercontent.com/HKUDS/nanobot/main/scripts/install.sh \
  || { rm -f "$script"; echo "FAIL: nanobot's install.sh did not download"; exit 1; }
chmod 644 "$script"
# RUNNING OUT EXITS 1, not WARN: install.sh creates ~/.nanobot/venv and its selection record
# before pip runs, so a failed run leaves this scenario's only witness.
retry "nanobot's installer" try_user "nanobot's installer" \
  "NANOBOT_SKIP_WIZARD=1 PYTHON=$py timeout 900 sh $script </dev/null && ~/.nanobot/venv/bin/python -I -m nanobot --version" \
  || { rm -f "$script"; echo "FAIL: nanobot did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user '~/.local/bin/nanobot --version </dev/null' 2>&1 | tail -1)"
try_user "nanobot onboard" 'timeout 120 ~/.local/bin/nanobot onboard </dev/null' || true
home="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
echo "--- what ~/.nanobot holds:"
as_user_ls "$home/.nanobot" | sed 's/^/      /'
echo "--- the launcher: $(as_user_ls "$home/.local/bin" | grep -i nanobot | tr '\n' ' ')"
exit 0
