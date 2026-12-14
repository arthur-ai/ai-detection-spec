#!/bin/zsh
# nanobot (HKUDS) from PyPI `nanobot-ai` with `uv tool install`, the install its README lists
# beside the curl installer, and never run. Its command is `nanobot`; the tool directory is
# named for the package, and the pypi route reads that name back.
#
# NOT RUN, so ~/.nanobot does not exist and the tool directory is the only witness: the setup
# fails if the directory is there. 150-linux-nanobot-installer proves ~/.nanobot.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
brew install uv
# --python 3.12, for 25's reason: the runner's newest Python can be one a dependency ships no
# wheel for yet. nanobot-ai declares requires-python >=3.11.
retry "uv tool install nanobot-ai" uv tool install --python 3.12 nanobot-ai \
  || { echo "FAIL: nanobot-ai did not install" >&2; exit 1; }
uv tool list 2>/dev/null | sed 's/^/  /'
ls -d "$HOME/.local/share/uv/tools/"*/ 2>/dev/null | sed 's/^/  dir: /'
ls -1 "$HOME/.local/bin/" 2>/dev/null | grep -i nanobot | sed 's/^/  bin: /'
[ ! -e "$HOME/.nanobot" ] || { echo "FAIL: ~/.nanobot exists before any run" >&2; exit 1; }
exit 0
