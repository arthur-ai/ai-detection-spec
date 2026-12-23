#!/bin/zsh
# THE GEMINI CLI FORMULA, INSTALLED AFTER HOMEBREW DISABLED IT.
#
# Homebrew disabled `gemini-cli` on 2026-12-18 (`because: :unsupported`), and a plain
# `brew install gemini-cli` refuses since. 21-cli-agents-homebrew failed on it in run
# 50911091958. The Macs that installed it before then still have it, so the token has to
# keep matching.
#
# `--force` IS HOMEBREW'S OWN WAY PAST THE REFUSAL. formula_installer.rb raises on a disabled
# formula only without it, read in Homebrew 7.0.21. A disabled cask has no such flag.
# Measured 2026-12-21 in a macOS 26 guest: brew poured 0.74.0 from its bottle, and
# homebrew_packages renders it `gemini-cli`.
#
# IT HAS AN END. Homebrew removes a disabled formula about a year after its disable date
# (REMOVE_DISABLED_TIME_WINDOW in deprecate_disable.rb), and this install then fails with no
# commit here. The value is superseded then, from this scenario's own record:
# docs/identifier-lifecycle.md has the command.
#
# ONLY HERE, never in 21-cli-agents-homebrew: with `--force` on every formula there, the next
# one Homebrew disables would install without a word.
#
# NEVER RUN THIS SETUP ON A MANAGED HOST. It installs software its packager withdrew, which
# is safe only because the guest is disposable, unenrolled and holds no credentials.
#
# WARN rather than exit on a failed install: the assertion is where a missing agent should
# be reported, because it names which one.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew

retry "brew install --force gemini-cli" brew install --force gemini-cli || true
brew list --versions gemini-cli | sed 's/^/  /' || true
