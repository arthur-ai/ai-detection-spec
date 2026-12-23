#!/bin/bash
# The Perplexity CLI through its curl installer, releases.perplexity.ai/install.sh, run as the
# scenario user and then `perplexity --version`. Read off probe runs 50871365258 and
# 50872355121 on 2026-12-21, 2026.12.21.1797817295: it links ~/.local/bin/perplexity to
# ~/.local/share/perplexity/cli/current/perplexity and writes nothing else, so that link is
# perplexity-desktop's only witness here. The script refuses to run without openssl ("openssl
# is required to install Perplexity") on Fedora 41 and Amazon Linux 2023, and without cmp
# ("cmp is required") on Rocky 9, so both are installed first.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip openssl diffutils || true
script=$(mktemp /tmp/perplexity-install.XXXXXX)
retry "the Perplexity CLI's install.sh" curl --retry 3 -fsSLo "$script" \
  https://releases.perplexity.ai/install.sh \
  || { rm -f "$script"; echo "FAIL: the Perplexity CLI's install.sh did not download"; exit 1; }
chmod 644 "$script"
# Judged by what it should leave, and exits 1 on running out: with no link the assertion
# would only say perplexity-desktop is missing, not why.
retry "the Perplexity CLI installer" try_user "the Perplexity CLI installer" \
  "timeout 300 sh $script </dev/null && test -x ~/.local/bin/perplexity" \
  || { rm -f "$script"; echo "FAIL: the Perplexity CLI did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user 'timeout 30 ~/.local/bin/perplexity --version </dev/null' 2>&1 | head -1)"
exit 0
