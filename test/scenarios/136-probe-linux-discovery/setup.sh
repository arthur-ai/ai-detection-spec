#!/bin/bash
# PROBE ONLY, never merged: what OpenWorker, Capy and Qoder serve on Linux. Lists release
# assets and update feeds, installs a .deb or .rpm where one exists, unpacks a tarball to read
# its layout, and prints what osquery reads. Every line is also joined into ::warning
# annotations. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe Linux $(uname -m) part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
arch=$(dpkg --print-architecture)
say "runner: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m)"
WORK=$(mktemp -d)
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk0"

# --- second pass: Capy's .deb, after fresh lists, and the archive's own `capy` if any ---------
sudo apt-get -qq update >/dev/null 2>&1
say "apt-cache policy capy (before): $(apt-cache policy capy 2>&1 | tr '\n' ' ' | cut -c1-200)"
case "$arch" in amd64) p=capy-0.11.1-amd64.deb ;; arm64) p=capy-0.11.1-arm64.deb ;; esac
f="$WORK/$p"; curl -sSL --retry 2 --max-time 900 -o "$f" "https://downloads.capy.ai/stable/$p"
say "deb Depends: $(dpkg-deb -f "$f" Depends | cut -c1-250)"
out=$(sudo apt-get -qq install -y --no-install-recommends "$f" 2>&1); rc=$?
say "install rc=$rc: $(echo "$out" | tail -5 | tr '\n' ' ' | cut -c1-300)"
say "dpkg -l capy: $(dpkg -l capy 2>&1 | tail -1)"
say "usr/bin: $(dpkg -L capy 2>/dev/null | grep -E '^/usr/bin/|\.desktop$|^/opt/Capy/[^/]*$' | head -12 | tr '\n' ' ')"
say "desktop file: $(grep -E '^(Name|Exec|StartupWMClass)=' /usr/share/applications/capy.desktop 2>/dev/null | tr '\n' ' ')"
# --- what landed --------------------------------------------------------------------------------
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk1"
say "new .desktop: $(comm -13 "$WORK/desk0" "$WORK/desk1" | tr '\n' ' ')"
say "osquery deb: $(sudo osqueryi --json "select name, version from deb_packages where name like '%capy%' or name like '%openworker%' or name like '%qoder%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
exit 1
