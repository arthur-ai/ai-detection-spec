#!/bin/zsh
# Sourced by scenario setup.sh scripts. Each scenario declares what it needs.
#
# On a GitHub-hosted macOS runner these are all preinstalled and every function is a
# no-op, which is most of why running scenarios on the runner is cheaper than in a VM.
# On a bare Tart image (the local development path) they install what is missing.

# retry <label> <cmd> [args...]: three attempts, 15s then 45s apart. A byte-identical copy
# of lib/guest-linux.sh's, which says why and what running out must not become; test/lint.sh
# holds the two together. Copied rather than shared because run.sh puts only this file in
# the guest, and the same lines are valid zsh and bash.
retry() {
  local label="$1" wait; shift
  for wait in 15 45 done; do
    "$@" && return 0
    [ "$wait" = done ] && break
    echo "      retrying $label in ${wait}s" >&2; sleep "$wait"
  done
  echo "WARN: $label failed after three attempts" >&2
  return 1
}

# install_dmg <dmg> <App.app>: mount read-only, copy the bundle into /Applications so the
# `apps` table sees it the way it sees every other install, unmount, and print the id and
# version the plist carries. Non-zero at the first step that fails, with the image detached,
# so a caller can WARN and go on: under `set -e` a bare hdiutil failure cost every install
# after it, and the assertion then named two missing agents for one bad download.
install_dmg() {
  local dmg="$1" app="$2" mnt key
  mnt="$(mktemp -d /tmp/dmg.XXXXXX)"
  hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$dmg" >/dev/null || return 1
  rm -rf "/Applications/$app"
  if ! ditto "$mnt/$app" "/Applications/$app"; then
    hdiutil detach "$mnt" >/dev/null 2>&1
    return 1
  fi
  # The copy is done by now, so a detach that fails is reported and does not fail the
  # install: the assertion reads /Applications, and an image left mounted is a lab fact.
  hdiutil detach "$mnt" >/dev/null || echo "WARN: $dmg is still mounted at $mnt" >&2
  for key in CFBundleIdentifier CFBundleShortVersionString; do
    plutil -extract "$key" raw "/Applications/$app/Contents/Info.plist" | sed "s/^/  $key /"
  done
}

need_clt() {
  xcode-select -p >/dev/null 2>&1 && return 0
  echo "--- installing Command Line Tools"
  # The usual `xcode-select --install` opens a GUI dialog, which is useless over SSH.
  # This is the documented headless route: the placeholder makes the CLT package visible
  # to softwareupdate, which can then install it non-interactively.
  sudo -n touch /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
  local label
  label=$(softwareupdate -l 2>/dev/null | grep -B1 -E 'Command Line (Developer|Tools)' \
          | awk -F'* ' '/\*/ {print $2}' | sed 's/^Label: //' | tail -1)
  [ -n "$label" ] && sudo -n softwareupdate -i "$label" --verbose
  sudo -n rm -f /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
  xcode-select -p >/dev/null 2>&1
}

# FRESH METADATA, ONCE, FOR EVERY HOMEBREW INSTALL. A runner image carries the formula and
# cask lists it was built with, and an install does not refresh them. The version they name
# installs until the vendor deletes that file, and then fails with no commit behind it:
#
#   node               26.8.1 listed, 26.12.1 served             2026-10-25
#   thebrowsercompany-dia  1.47.2 listed, 404                    2026-10-08, in 13
#   devin-cli          3000.12.43 listed, 403                    run 44229247235, in 22
#   devin-desktop      3.12.59 listed, 404; the cask had been at 3.14 for three days
#                                                                runs 45229382214, 45272022980, in 10
#
# Each was refreshed where it failed, which left every other install to fail the same way.
# The output is kept for a failure, so a stale-metadata error after it can be told from a
# failed update. 12-chatgpt-pre-rename wants an old build and takes it by direct download.
need_brew() {
  if [ ! -x /opt/homebrew/bin/brew ]; then
    need_clt || { echo "FAIL: Command Line Tools are a Homebrew prerequisite" >&2; return 1; }
    echo "--- installing Homebrew"
    NONINTERACTIVE=1 /bin/bash -c \
      "$(curl --retry 3 -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || return 1
  fi
  eval "$(/opt/homebrew/bin/brew shellenv)"
  [ -n "${BREW_METADATA_FRESH:-}" ] && return 0
  local out
  if out=$(brew update 2>&1); then
    BREW_METADATA_FRESH=1
  else
    echo "WARN: brew update failed; formula and cask metadata may be stale:"
    printf '%s\n' "$out" | tail -5 | sed 's/^/      /'
  fi
  return 0
}

# need_node [min]   min: a major (24) or a full version (26.12.1)
#
# WITH NO ARGUMENT THIS IS PRESENCE-ONLY, which is what it has always been. That default is
# deliberate: a scenario that just needs `npm`
# on PATH should not start upgrading the runner's toolchain underneath itself.
#
# The presence-only test is also what broke 55-openclaw-npm. GitHub's macOS images ship a
# Homebrew node@22, so `command -v npm` succeeded and nothing ever asked which node that
# was. openclaw 2026.9.3, published 2026-09-08 13:06Z, raised its engines floor from
# `>=22.22.3 <23 || >=24.15.0 <25 || >=25.9.0` to `>=24.16.0 <25 || >=26.1.0`; the
# runner's 22.23.2 stopped qualifying and the package's own preinstall refused to install.
# The scheduled run three hours earlier had fetched 2026.9.2 and passed, so the suite went
# red with no commit behind it. A version floor is the part that was missing.
#
# UPGRADING INSTALLS NODEJS.ORG'S BUILD, NOT HOMEBREW'S, the newest release of min's major,
# as the Linux helper does. Homebrew links node against its own sqlite, and its node 26.15.0
# on sqlite 3.55.0 stopped OpenClaw's gateway on 2026-12-09: ERR_SQLITE_ERROR "database
# schema has changed" on an empty state directory, 2026.12.5 included, which had passed on
# Homebrew's 26.14.0 the night before. nodejs.org's 26.15.0, which bundles sqlite 3.54.1,
# listened (probe runs 48424977321 and 48429744724).
#
# NPM'S GLOBAL PREFIX DOES NOT MOVE with it: it stays the one the machine's npm already used,
# /opt/homebrew on the runners, which osquery's npm_packages reads and the green runs
# measured. Under the build's own directory a global would produce zero npm rows, a machine
# with no globals wearing the same face as one we installed a global on.
#
# A FULL VERSION IS ACCEPTED, because a major floor let the same failure through again.
# openclaw 2026.10.6, published 2026-10-22, moved to `>=24.22.1 <25 || >=26.12.1`; the
# runner's preinstalled 26.8.1 met `need_node 24` and not the range, so nothing upgraded
# and the preinstall refused. The comparison is field by field, in awk so it reads the same
# under zsh and bash. It still cannot say `<25`; openclaw's preinstall names the version
# and exits 1, which keeps that case loud.
version_at_least() {  # version_at_least HAVE MIN: dotted numeric, missing fields are 0
  awk -v a="$1" -v b="$2" 'BEGIN { n = split(a, x, "."); m = split(b, y, ".")
    for (i = 1; i <= (n > m ? n : m); i++) {
      if (x[i] + 0 > y[i] + 0) exit 0; if (x[i] + 0 < y[i] + 0) exit 1 }
    exit 0 }'
}

need_node() {
  local min=${1:-0} have='' prefix='' v arch dir
  if command -v npm >/dev/null 2>&1; then
    # `node -v | sed` and not `node -v` alone: with no node on PATH the pipeline is still
    # sed's exit status, so this yields an empty string rather than tripping `set -e` in
    # the caller before the check below can say what was wrong.
    have=$(node -v 2>/dev/null | sed 's/^v//')
    if [ "$min" = 0 ]; then return 0; fi
    if [ -n "$have" ] && version_at_least "$have" "$min"; then return 0; fi
    echo "--- node ${have:-unknown} is below the $min this scenario needs; installing nodejs.org's build"
    prefix=$(npm prefix -g 2>/dev/null)
  fi
  [ -n "$prefix" ] || { need_brew && prefix=$(brew --prefix); } || return 1
  case "$(uname -m)" in arm64) arch=arm64 ;; *) arch=x64 ;; esac
  v=$(curl --retry 3 -fsSL https://nodejs.org/dist/index.json | python3 -c '
import json, re, sys
floor = [int(f) for f in sys.argv[1].split(".")]
floor += [0] * (3 - len(floor))
for r in json.load(sys.stdin):
    if not re.fullmatch(r"v\d+\.\d+\.\d+", r["version"]):  # a pre-release, such as -alpha
        continue
    have = [int(f) for f in r["version"][1:].split(".")]
    if have >= floor and (floor[0] == 0 or have[0] == floor[0]):
        print(r["version"])
        break
else:
    sys.exit(1)' "$min") \
    || { echo "FAIL: no nodejs.org release of node ${min%%.*} at or above $min" >&2; return 1; }
  dir="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/node-$v-darwin-$arch"
  # Through a file, not a pipe: bsdtar reads empty input as an empty archive and exits 0, so
  # a failed download piped into it would never reach this `||`.
  mkdir -p "$dir" \
    && curl --retry 3 -fsSL -o "$dir.tar.gz" "https://nodejs.org/dist/$v/node-$v-darwin-$arch.tar.gz" \
    && tar -xzf "$dir.tar.gz" -C "$dir" --strip-components 1 \
    || { echo "FAIL: nodejs.org's node $v did not download or unpack" >&2; return 1; }
  export PATH="$dir/bin:$PATH" NPM_CONFIG_PREFIX="$prefix"
  hash -r 2>/dev/null || true
  have=$(node -v 2>/dev/null | sed 's/^v//')
  if [ -z "$have" ] || ! version_at_least "$have" "$min"; then
    echo "FAIL: need node >= $min, have ${have:-none} after installing nodejs.org's $v" >&2
    return 1
  fi
  echo "  node v$have from nodejs.org; npm globals in $(npm prefix -g)"
}
