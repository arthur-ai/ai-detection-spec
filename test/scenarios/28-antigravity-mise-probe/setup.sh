#!/bin/zsh
# PROBE: what `mise use -g antigravity-cli@latest` writes on macOS.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
echo "=== Google's install.sh, as served now ==="
sh_tmp="$(mktemp -t agyinstall).sh"
retry "install.sh download" curl --retry 3 -fsSL -o "$sh_tmp" https://antigravity.google/cli/install.sh || true
wc -c "$sh_tmp"; shasum -a 256 "$sh_tmp"
grep -n -i -E 'dir|path|bin|home|xdg|ln |mv |cp |install|prefix|agy|url' "$sh_tmp" | head -150 | sed 's/^/  | /'
touch "$HOME/.probe-marker"; sleep 1
bash "$sh_tmp" 2>&1 | tail -40 || true
echo "=== written under HOME since the marker ==="
find "$HOME" -newer "$HOME/.probe-marker" -not -path "$HOME/Library/Caches/*" -not -path "$HOME/work/*" -not -path "$HOME/.cache/*" 2>/dev/null | head -60 | while read -r p; do ls -ld "$p"; done
ls -la "$HOME/.local/bin" 2>&1
"$HOME/.local/bin/agy" --version || true
rm -f "$HOME/.local/bin/agy"
retry "the mise installer" sh -c 'curl --retry 3 -fsSL https://mise.run | sh' || echo "WARN: mise did not install"
export PATH="$HOME/.local/bin:$PATH"
mise --version || true
retry "mise use antigravity-cli" mise use -g antigravity-cli@latest || echo "WARN: mise use failed"
mise ls || true; mise where antigravity-cli || true
echo "=== tree ==="
find "$HOME/.local/share/mise/installs" "$HOME/.local/share/mise/shims" -maxdepth 4 -exec ls -ld {} \; 2>&1 | head -80
ls -la "$HOME/.local/bin" "$HOME/Library/Application Support/mise" "$HOME/.config/mise" 2>&1 | head -40
"$HOME/.local/share/mise/installs/antigravity-cli/latest/agy" --version || true
echo "=== osqueryi ==="
osqueryi --json "SELECT path, type, symlink, size FROM file WHERE path LIKE '/Users/%/.local/share/mise/installs/%/' OR path LIKE '/Users/%/.local/share/mise/installs/%/%/' OR path LIKE '/Users/%/.local/share/mise/installs/%/%/%'" 2>&1 | head -80
exit 0
