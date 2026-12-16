#!/bin/zsh
# QwenPaw (Alibaba AgentScope) from PyPI `qwenpaw` with `uv tool install`, and never run. The
# wheel's commands are `qwenpaw`, `copaw` and `qwenpawmail-mcp`; the tool directory is named
# for the package, and the pypi route reads that name back.
#
# NOT RUN, so ~/.qwenpaw does not exist and the tool directory is the only witness: the setup
# fails if the directory is there. 152 and 153 prove ~/.qwenpaw through the installers.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
brew install uv
# --python 3.12, for 25's reason: the runner's newest Python can be one a dependency ships no
# wheel for yet. qwenpaw declares requires-python >=3.11,<3.14.
retry "uv tool install qwenpaw" uv tool install --python 3.12 qwenpaw \
  || { echo "FAIL: qwenpaw did not install" >&2; exit 1; }
uv tool list 2>/dev/null | sed 's/^/  /'
ls -d "$HOME/.local/share/uv/tools/"*/ 2>/dev/null | sed 's/^/  dir: /'
ls -1 "$HOME/.local/bin/" 2>/dev/null | grep -i -E 'paw' | sed 's/^/  bin: /'
[ ! -e "$HOME/.qwenpaw" ] || { echo "FAIL: ~/.qwenpaw exists before any run" >&2; exit 1; }
exit 0
