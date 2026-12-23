#!/bin/bash
# Sakana Code through its curl installer, dl.code.sakana.ai/cli/install.sh, run as the
# scenario user, then `sakana -p` once without a key. First read by this scenario's CI run:
# the README says the installer writes ~/.local/bin/sakana and that ~/.sakana is its home,
# and the listing at the end is what the catalog's comments are corrected from.
# SAKANA_NO_MODIFY_PATH keeps it out of the user's shell rc, which nothing here reads.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# The README names curl, tar, gzip, mktemp and sha256sum; the last two are coreutils.
need_pkgs tar gzip || true
script=$(mktemp /tmp/sakana-install.XXXXXX)
retry "Sakana Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://dl.code.sakana.ai/cli/install.sh \
  || { rm -f "$script"; echo "FAIL: Sakana Code's install.sh did not download"; exit 1; }
chmod 644 "$script"
# Retried as a whole and judged by what it should leave, for 134's reason. RUNNING OUT EXITS
# 1: if the installer creates ~/.sakana before its download, a failed run leaves one of the
# two witnesses and must_contain_text would pass on it.
if ! retry "Sakana Code's installer" try_user "Sakana Code's installer" \
     "SAKANA_NO_MODIFY_PATH=1 timeout 300 sh $script </dev/null && test -x ~/.local/bin/sakana"; then
  rm -f "$script"
  echo "FAIL: Sakana Code did not install on $(uname -m)"
  exit 1
fi
rm -f "$script"
# Fails at authentication with no key; run so that a home the first run writes is written.
as_user 'timeout 60 ~/.local/bin/sakana -p "say hi" </dev/null' >/dev/null 2>&1 || true
echo "--- version: $(as_user 'timeout 30 ~/.local/bin/sakana --version </dev/null' 2>&1 | head -1)"
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ ~/.local/bin/* ~/.local/share/*/ 2>&1' | sed 's/^/      /'
exit 0
