#!/bin/zsh
# THE GEMINI CLI FORMULA, INSTALLED AFTER HOMEBREW DISABLED IT.
#
# Homebrew disabled `gemini-cli` on 2026-12-18 (`because: :unsupported`), and `brew install
# gemini-cli` refuses since. 21-cli-agents-homebrew failed on it in run 50911091958. The
# Macs that installed it before then still have it, so the token has to keep matching.
#
# THE BOTTLE IS HOMEBREW'S OWN, still served from ghcr.io. The formula is homebrew-core's
# at a pinned commit, less its `deprecate!` and `disable!` lines, in a tap on this machine.
# `root_url` is added because a tap's bottles are otherwise looked for under the tap's own
# name. Measured 2026-12-21 in a macOS 26 guest: brew poured 0.74.0 from the bottle, and
# homebrew_packages renders it `gemini-cli` at /opt/homebrew/Cellar/gemini-cli.
#
# NEVER RUN THIS SETUP ON A MANAGED HOST. It installs software its packager withdrew, which
# is safe only because the guest is disposable, unenrolled and holds no credentials.
#
# WARN rather than exit on a failed download, hash or install: the assertion is where a
# missing agent should be reported, because it names which one.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew

REV=d94f55c2b4935e9a24a890d921561bc10a0ce060
SHA=bc62d23b1329379eba11f8dd5617d1d86168316349aa268115b8996dd3402eff
URL="https://raw.githubusercontent.com/Homebrew/homebrew-core/${REV}/Formula/g/gemini-cli.rb"
RB=/tmp/gemini-cli.rb
TAP=local/withdrawn

# retry says so itself when a command fails for the third time.
if retry "gemini-cli formula download" curl -fsSL -o "$RB" "$URL"; then
  if [ "$(shasum -a 256 "$RB" | cut -d' ' -f1)" != "$SHA" ]; then
    echo "WARN: the gemini-cli formula is not the one this scenario read, so it was not installed"
  else
    brew tap-new --no-git "$TAP" >/dev/null
    dir="$(brew --repository "$TAP")/Formula"
    mkdir -p "$dir"
    awk '/^  (deprecate|disable)! / { next }
         { print }
         /^  bottle do$/ { print "    root_url \"https://ghcr.io/v2/homebrew/core\"" }' \
      "$RB" > "$dir/gemini-cli.rb"
    retry "brew install $TAP/gemini-cli" brew install "$TAP/gemini-cli" || true
  fi
fi
brew list --versions gemini-cli | sed 's/^/  /' || true
