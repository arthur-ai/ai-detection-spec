#!/bin/zsh
# The Perplexity CLI through its curl installer, releases.perplexity.ai/install.sh, on macOS,
# then `perplexity --version`. Read off probe run 50871365258 on macOS 15 and 26 on
# 2026-12-21, 2026.12.21.1797817295: ~/.local/bin/perplexity, a link into
# ~/.local/share/perplexity/cli/versions/, and nothing else. No app is installed, so that link
# is perplexity-desktop's only witness here; expected.json holds the bundle id absent.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
script=$(mktemp /tmp/perplexity-install.XXXXXX)
retry "the Perplexity CLI's install.sh" curl --retry 3 -fsSLo "$script" \
  https://releases.perplexity.ai/install.sh \
  || { rm -f "$script"; echo "FAIL: the Perplexity CLI's install.sh did not download"; exit 1; }
# Stopped after 300s, as 31's installer is: stock macOS has no `timeout`.
retry "the Perplexity CLI installer" bash -c "perl -e 'alarm 300; exec @ARGV' sh '$script' </dev/null && test -x \"\$HOME/.local/bin/perplexity\"" \
  || { rm -f "$script"; echo "FAIL: the Perplexity CLI did not install"; exit 1; }
rm -f "$script"
echo "--- perplexity: $(perl -e 'alarm 30; exec @ARGV' "$HOME/.local/bin/perplexity" --version </dev/null 2>&1 | head -1)"
exit 0
