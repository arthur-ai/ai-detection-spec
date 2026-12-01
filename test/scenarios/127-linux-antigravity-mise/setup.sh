#!/bin/bash
# PROBE: what `mise use -g antigravity-cli@latest` writes on Linux. Logs everything; the final
# scenario is written from this run.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip xz-utils || true
home="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"

retry "the mise installer" try_user "the mise installer" \
  'set -o pipefail; curl --retry 3 -fsSL https://mise.run | sh' || echo "WARN: mise did not install"
try_user "mise version" 'mise --version; mise registry antigravity-cli; mise registry agy' || true
retry "mise use antigravity-cli" try_user "mise use antigravity-cli" \
  'mise use -g antigravity-cli@latest' || echo "WARN: mise use failed"
try_user "mise ls" 'mise ls; mise where antigravity-cli; mise which agy; mise which antigravity' || true
echo "=== tree of ~/.local/share/mise (installs, shims) ==="
sudo find "$home/.local/share/mise/installs" "$home/.local/share/mise/shims" -maxdepth 4 \
  -printf '  %y %M %s %p -> %l\n' 2>&1 | head -80
echo "=== top-level dotdirs and ~/.local/bin ==="
sudo ls -la "$home" "$home/.local/bin" "$home/.config" 2>&1 | sed 's/^/  /'
try_user "agy --version" "$home/.local/share/mise/installs/antigravity-cli/latest/agy --version" || true
try_user "file" "file $home/.local/share/mise/installs/antigravity-cli/*/* 2>&1 | head" || true

echo "=== alias: mise install agy@latest into a separate data dir ==="
try_user "mise install agy" "MISE_DATA_DIR=$home/mise-alias mise install agy@latest" || true
sudo find "$home/mise-alias/installs" -maxdepth 2 -printf '  %y %p -> %l\n' 2>&1 | head -20
sudo rm -rf "$home/mise-alias"

echo "=== Google's install.sh, as served now ==="
sh_tmp="$(mktemp --suffix=.sh)"
retry "install.sh download" curl --retry 3 -fsSL -o "$sh_tmp" https://antigravity.google/cli/install.sh || true
wc -c "$sh_tmp"; sha256sum "$sh_tmp"
echo "--- relevant lines:"
grep -n -i -E 'dir|path|bin|home|xdg|ln |mv |cp |install|prefix|agy|url' "$sh_tmp" | head -150 | sed 's/^/  | /'
echo "--- full script:"
sed 's/^/  : /' "$sh_tmp" | head -400
SCENARIO_USER=priya need_user
h2="$(getent passwd priya | cut -d: -f6)"
SCENARIO_USER=priya as_user 'touch ~/.probe-marker; sleep 1'
SCENARIO_USER=priya try_user "install.sh as priya" "set -o pipefail; bash $sh_tmp 2>&1 | tail -40" || true
chmod 644 "$sh_tmp"
SCENARIO_USER=priya try_user "install.sh as priya (run, verbose)" "set -o pipefail; curl --retry 3 -fsSL https://antigravity.google/cli/install.sh | bash" || true
echo "=== written under priya's home since the marker ==="
sudo find "$h2" -newer "$h2/.probe-marker" -printf '  %y %M %s %p -> %l\n' 2>&1 | grep -v '/.cache/' | head -80
sudo find "$h2/.cache" -maxdepth 2 -newer "$h2/.probe-marker" -printf '  %y %s %p\n' 2>&1 | head -20
SCENARIO_USER=priya try_user "agy --version (installer)" 'command -v agy; agy --version' || true
sudo userdel -r priya >/dev/null 2>&1 || true

echo "=== osqueryi over the mise installs ==="
sudo -n /usr/bin/osqueryi --json "SELECT path, type, symlink, size FROM file WHERE path LIKE '/home/%/.local/share/mise/installs/%/' OR path LIKE '/home/%/.local/share/mise/installs/%/%/' OR path LIKE '/home/%/.local/share/mise/installs/%/%/%' OR path LIKE '/home/%/.local/share/mise/shims/%'" 2>&1 | head -120
exit 0
