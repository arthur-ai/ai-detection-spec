#!/bin/bash
# PROBE, not a scenario: Lumo Code's curl installer, then what it and a run without a login
# leave in the home, and what PyPI `lumo` (an unrelated library) leaves in a scratch home.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip findutils || true
home="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
as_user 'touch ~/.probe-marker; sleep 1'
script=$(mktemp /tmp/lumo-install.XXXXXX)
retry "Lumo Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://lumo.protondownload.com/code/latest/install.sh \
  || { rm -f "$script"; echo "FAIL: install.sh did not download"; exit 1; }
chmod 644 "$script"
echo "--- install.sh head:"; head -5 "$script"; grep -n -E '^(RELEASE|COMING_SOON)=' "$script" || true
retry "Lumo Code's installer" try_user "Lumo Code's installer" \
  "timeout 300 sh $script </dev/null && test -x ~/.local/bin/lumo" || echo "PROBE: install failed"
echo "--- new under home after install:"
as_user 'find ~ -mindepth 1 -maxdepth 4 -newer ~/.probe-marker ! -path "*/.probe-marker" | sort; ls -la ~/.local/bin'
echo "--- version: $(as_user 'timeout 30 ~/.local/bin/lumo --version </dev/null' 2>&1 | head -3)"
echo "--- new under home after --version:"
as_user 'find ~ -mindepth 1 -maxdepth 3 -newer ~/.probe-marker | sort'
echo "--- lumo -p hi (no login):"
as_user 'timeout 60 ~/.local/bin/lumo -p hi </dev/null 2>&1 | head -20; echo "exit ${PIPESTATUS[0]}"' || true
echo "--- new under home after -p:"
as_user 'find ~ -mindepth 1 -maxdepth 4 -newer ~/.probe-marker | sort'
echo "--- --help head:"; as_user 'timeout 30 ~/.local/bin/lumo --help </dev/null 2>&1 | head -40' || true
rm -f "$script"
# PyPI `lumo`, in a scratch home that the scan does not read: does it write ~/.lumo and a
# ~/.local/bin/lumo? Ubuntu runner only, where python3 and venv exist.
if command -v python3 >/dev/null && python3 -m venv /tmp/plv >/dev/null 2>&1; then
  ph=$(mktemp -d /tmp/plh.XXXXXX)
  /tmp/plv/bin/pip install -q lumo==1.1.0 fire uv 2>&1 | tail -3 || true
  echo "--- PyPI lumo: libhome"
  HOME=$ph /tmp/plv/bin/python -c 'from lumo.proc import path; print(path.libhome())' 2>&1 | tail -3 || true
  HOME=$ph timeout 60 /tmp/plv/bin/lumo --help </dev/null 2>&1 | head -5 || true
  HOME=$ph timeout 120 /tmp/plv/bin/uv tool install lumo==1.1.0 2>&1 | tail -3 || true
  echo "--- PyPI lumo scratch home:"; find "$ph" -maxdepth 4 | sed "s|$ph|~|" | sort | head -40
  ls -la "$ph/.local/bin" 2>&1 || true
  rm -rf "$ph" /tmp/plv
else
  echo "PROBE: no python3 venv here; PyPI lumo not tried"
fi
exit 0
