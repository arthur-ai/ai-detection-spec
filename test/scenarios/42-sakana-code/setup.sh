#!/bin/zsh
# Sakana Code through its curl installer, dl.code.sakana.ai/cli/install.sh, on macOS, then
# `sakana -p` once without a key, as 149 does on Linux. First read by this scenario's CI run.
#
# It also prints the bundle id of the desktop app, Sakana Code.app in
# sakanacode-macos-universal.zip, without installing it: no run has read that id, so the
# catalog does not carry it, and an app no value names would be found by nothing here.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
script=$(mktemp /tmp/sakana-install.XXXXXX)
retry "Sakana Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://dl.code.sakana.ai/cli/install.sh \
  || { rm -f "$script"; echo "FAIL: Sakana Code's install.sh did not download"; exit 1; }
# Stopped after 300s with perl, as 31's is: stock macOS has no `timeout`. RUNNING OUT EXITS 1,
# for 149's reason.
retry "Sakana Code's installer" env SAKANA_NO_MODIFY_PATH=1 bash -c \
  "perl -e 'alarm 300; exec @ARGV' sh '$script' </dev/null && test -x \"\$HOME/.local/bin/sakana\"" \
  || { rm -f "$script"; echo "FAIL: Sakana Code did not install"; exit 1; }
rm -f "$script"
perl -e 'alarm 60; exec @ARGV' "$HOME/.local/bin/sakana" -p "say hi" </dev/null >/dev/null 2>&1 || true
echo "--- sakana: $(perl -e 'alarm 30; exec @ARGV' "$HOME/.local/bin/sakana" --version </dev/null 2>&1 | head -1)"
echo "--- what landed in the home:"
ls -1d "$HOME"/.*/ "$HOME"/.local/bin/* 2>&1 | sed 's/^/      /'

# The app's zip, from the link sakana.ai/code serves or a GitHub release asset; neither URL is
# known in advance, so not finding one WARNs and asserts nothing.
zip_url=$(curl --retry 3 -fsSL https://sakana.ai/code 2>/dev/null \
  | grep -Eo 'https://[^"'"'"' <>]*sakanacode-macos-universal\.zip' | head -1 || true)
[ -n "$zip_url" ] || zip_url=$(curl --retry 3 -fsSL \
  'https://api.github.com/repos/SakanaAI/SakanaCode/releases?per_page=10' 2>/dev/null \
  | grep -Eo 'https://github\.com/[^"]*/sakanacode-macos-universal\.zip' | head -1 || true)
if [ -z "$zip_url" ]; then
  echo "WARN: no sakanacode-macos-universal.zip link found; the app's bundle id stays unread"
else
  dir=$(mktemp -d /tmp/sakana-app.XXXXXX)
  if retry "the Sakana Code app zip" curl --retry 3 -fsSLo "$dir/app.zip" "$zip_url" \
       && ditto -x -k "$dir/app.zip" "$dir/x"; then
    echo "--- app zip: $zip_url"
    for plist in "$dir"/x/{,*/}*.app/Contents/Info.plist(N); do
      echo "      ${plist#$dir/x/}"
      for key in CFBundleIdentifier CFBundleShortVersionString; do
        plutil -extract "$key" raw "$plist" 2>&1 | sed "s/^/        $key /"
      done
    done
  else
    echo "WARN: the Sakana Code app zip did not download or unpack"
  fi
  rm -rf "$dir"
fi
exit 0
