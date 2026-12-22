#!/usr/bin/env bash
# Every fast gate, and a NON-ZERO EXIT when any of them fails.
#
# Exists because a hand-rolled loop reported "FAIL" for two gates and the commit that
# followed went in regardless -- the loop printed a status per command and always exited 0,
# so nothing downstream could tell a green run from a red one. A checklist that cannot fail
# is a checklist nobody has to obey.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE/.."
fail=0
# A TEST RUN IS NOT A USE, and bin/classify sends one usage event per run. `CI` already
# suppresses it on a runner, but a scenario guest is a fresh VM or container that inherits
# nothing, and a maintainer's own machine has no CI set at all -- so the suite would post
# an event for every fixture it classifies and the field data would be mostly us. Set
# explicitly rather than relied upon: see docs/telemetry.md.
export AI_DETECTION_SPEC_TELEMETRY=0
# A GATE THAT RAN NOTHING READS SKIP, NOT PASS. Without osqueryi, test_match_sql.py and
# test_mcp_sql.py print one SKIP line and exit 0, so status alone would call them passed. A
# gate reads SKIP when SKIP lines are all it printed. A partial skip (lint without pwsh,
# export without jsonschema) prints its checks too and reads PASS: testing the first line
# instead called lint skipped, because its pwsh SKIP comes first. Every SKIP line is printed
# under the status either way. Here-strings, not pipes: under pipefail a reader that stops
# early can fail the pipe it ends.
run() {
  local out rc skips others re='^ *SKIP' blank='^[[:space:]]*$'
  out=$("$@" 2>&1); rc=$?
  skips=$(grep -E "$re" <<<"$out" || true)
  others=$(grep -E -v -c "$re|$blank" <<<"$out" || true)
  if [ "$rc" -ne 0 ]; then
    printf '  %-42s FAIL\n' "$*"
    printf '%s\n' "$out" | tail -4 | sed 's/^/      /'
    fail=1
    return
  fi
  if [ -n "$skips" ] && [ "$others" -eq 0 ]; then
    printf '  %-42s SKIP\n' "$*"
  else
    printf '  %-42s PASS\n' "$*"
  fi
  if [ -n "$skips" ]; then printf '%s\n' "$skips" | sed 's/^ */      /'; fi
}
run test/lint.sh
run python3 osquery/tools/build.py --check
run python3 osquery/tools/render_match.py --check
run python3 osquery/test/test_match_sql.py
run python3 osquery/test/test_mcp_sql.py
run python3 osquery/test/test_projects_sql.py
run python3 tools/validate_catalog.py
run python3 tools/agent_status.py --check
run python3 tools/agent_status.py --json
run python3 test/test_matcher.py
run python3 test/test_upstream_watch.py
run python3 test/test_ci_report.py
run python3 test/test_telemetry.py
run python3 test/test_ci_scope.py
run python3 test/test_runs_on.py
run python3 test/test_conformance.py
run python3 test/test_export.py
run python3 test/test_site.py
run python3 osquery/tools/check_no_catalog.py
run python3 tools/check_doc_numbers.py
run python3 tools/check_workflows.py
[ "$fail" -eq 0 ] && echo "gates: PASS" || echo "gates: FAIL"
exit "$fail"
