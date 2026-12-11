#!/usr/bin/env bash
# Run one discovery scenario in a disposable macOS VM.
#
#   ./run.sh 30-local-models        run one scenario
#   ./run.sh --all                  run every scenario
#   KEEP_VM=1 ./run.sh 50-autonomous  leave the VM up for inspection
#
# Each run clones a pinned base image, provisions, queries, asserts, and destroys.
# Nothing touches the host. Safe to run repeatedly and in CI on a Mac runner.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/lib/vm.sh"; source "$HERE/lib/assert.sh"

: "${OSQUERY_VERSION:=5.23.1}"
: "${OSQI:=/usr/local/bin/osqueryi}"
: "${KEEP_VM:=0}"
ART="$HERE/artifacts"; mkdir -p "$ART"

run_scenario() {
  # Separate statements: bash expands every word of a `local` before assigning any
  # of them, so `local s="$1" vm="...${s}..."` sees s unset and trips `set -u`.
  local s="$1"
  local vm="arthur-disc-${s}-$$"
  local dir="$HERE/scenarios/$s"
  local rc=0
  [ -d "$dir" ] || { echo "no such scenario: $s" >&2; return 1; }

  echo "=== $s ==="
  vm_create "$vm"; vm_boot "$vm"
  trap '[ "$KEEP_VM" = "1" ] || vm_destroy "'"$vm"'"' RETURN

  # A scenario can be unrunnable rather than broken. The OpenClaw cask has a macOS floor,
  # and a Tart guest can never be newer than the host, so on an older host that is a fact
  # about the lab and not a defect in the query. Report it as SKIP: a failure nobody can act on
  # gets ignored, and an ignored suite stops being read at all.
  # The floor through tools/scenarios.py, which refuses the scenario's files here rather
  # than reading a misspelt key as no floor at all.
  local need guest
  need=$(python3 "$SCENARIOS_PY" field "$s" requires.min_macos) || return 1
  if [ "$need" -gt 0 ]; then
    guest=$(vm_ssh "$vm" "sw_vers -productVersion" | cut -d. -f1)
    if [ "$guest" -lt "$need" ]; then
      echo "SKIP: needs macOS >= $need, guest is $guest"
      echo "      $(python3 "$SCENARIOS_PY" field "$s" requires.why)"
      # Say how to fix it here, not in a README nobody opens while staring at a skip.
      echo "      To run it: on a macOS $need+ host, or explicitly ->"
      echo "        BASE_IMAGE=$(image_for_macos "$need") ./run.sh $s"
      echo
      return 2
    fi
  fi

  # osquery: the same official pkg an MDM would deploy — signed and notarized upstream, we
  # sign nothing.
  vm_ssh "$vm" "curl --retry 3 -fsSL -o /tmp/osquery.pkg https://pkg.osquery.io/darwin/osquery-${OSQUERY_VERSION}.pkg \
                && sudo -n installer -pkg /tmp/osquery.pkg -target / >/dev/null" \
    || { echo "FAIL: osquery ${OSQUERY_VERSION} did not install" >&2; return 1; }

  # Absolute path, deliberately. The pkg symlinks /usr/local/bin/osqueryi, but sudo's
  # secure_path is /usr/bin:/bin:/usr/sbin:/sbin, so `sudo osqueryi` is "command not found"
  # for root. A collection script deployed by an MDM runs as root too and hits exactly this
  # — invoke by path.
  vm_ssh "$vm" "test -x $OSQI" || { echo "FAIL: $OSQI missing after install" >&2; return 1; }

  # Ship the whole scenario tree, not just this one setup.sh: 90-demo-fleet composes its
  # siblings by path, and would silently run nothing if they were absent from the guest.
  # THE GUEST MIRRORS THE REPO, under /tmp/r, because scenarios.yml runs setup.sh from the
  # repo on a runner and a setup.sh finds files by relative path: ../../lib/guest.sh, and
  # ../../../osquery/bin/install-extension in the MCP scenarios. Landing guest.sh at
  # /tmp/guest.sh once broke every scenario on this path with "no such file or directory:
  # /guest.sh", and CI never saw it. The VM path is the one nothing else exercises.
  # ALL OF test/lib GOES, not the helpers some scenario was known to use: guest.sh alone was
  # shipped, and the MCP scenarios' mcp-initialize.sh, added later, never reached the guest.
  vm_ssh "$vm" "mkdir -p /tmp/r/test /tmp/r/osquery/bin"
  vm_put "$vm" "$HERE/../osquery/bin/install-extension" /tmp/r/osquery/bin/install-extension
  tar -C "$HERE" -czf "$ART/scenarios.tgz" scenarios lib
  vm_put "$vm" "$ART/scenarios.tgz" /tmp/scenarios.tgz
  vm_ssh "$vm" "tar -C /tmp/r/test -xzf /tmp/scenarios.tgz && test -r /tmp/r/test/lib/guest.sh \
                && test -x /tmp/r/test/lib/mcp-initialize.sh \
                && chmod +x /tmp/r/test/scenarios/*/setup.sh /tmp/r/osquery/bin/install-extension" \
    || { echo "FAIL: the guest tree under /tmp/r is not complete" >&2; return 1; }
  # Exit 3 from a setup script means "this environment cannot host this scenario" -- as
  # distinct from "setup broke". Some capabilities cannot be gated up front the way a macOS
  # version can: whether Docker can run inside a guest depends on nested virtualisation,
  # which you only discover by trying. A scenario that reports FAIL for that would train
  # people to ignore a red suite.
  local setup_rc=0
  vm_ssh "$vm" "/tmp/r/test/scenarios/$s/setup.sh" || setup_rc=$?
  if [ "$setup_rc" = "3" ]; then
    echo "SKIP: setup reported this environment cannot host the scenario"
    local why; why=$(python3 "$SCENARIOS_PY" field "$s" requires.why)
    [ -z "$why" ] || echo "      $why"
    echo
    return 2
  fi
  [ "$setup_rc" = "0" ] || { echo "FAIL: scenario setup failed (exit $setup_rc)" >&2; return 1; }

  # Run the SHIPPING ARTIFACT, not a reimplementation of it. A predecessor harness measured
  # gzip+base64 bytes of its own capture while the endpoint script emitted raw JSON -- so
  # the suite reported ~600B where the real artifact would have produced 34KB on a developer
  # Mac and blown the EA cap. Neither number was wrong on its own. Exercise what osquery/dist/ ships
  # and there is nothing left to drift. (That script predates this repo and is not in it;
  # the endpoint runs osquery/bin/discover, which the Linux harness exercises directly.)
  # The DARWIN artifact: this harness boots a macOS guest under Tart. The Linux
  # scenarios run in containers -- test/run-linux.sh -- and on the CI runner directly.
  #
  # A scenario that installs an osquery extension asserts on rows only discover --extension
  # adds, as scenarios.yml's macOS job says, and a `scheduled: true` one asserts on what
  # --write writes: every branch, the projects walk included, which no composed artifact
  # carries. Either way the guest gets the darwin bundle, which carries discover and every
  # file it reads, rather than a hand-picked copy of the tree: the artifact a management
  # platform would run, exercised the way it ships. An extension scenario gets the bundle
  # built with --mcp: the default one holds none of the opt-in MCP extension's files, and
  # --extension run from it says `requires:mcp-scan`.
  local ext sched start
  ext=$(python3 "$SCENARIOS_PY" field "$s" osquery_extension) || return 1
  sched=$(python3 "$SCENARIOS_PY" field "$s" scheduled) || return 1
  if [ -n "$ext" ] || [ "$sched" = true ]; then
    python3 "$HERE/../osquery/tools/bundle.py" --platform darwin ${ext:+--mcp} \
      --out "$ART/bundle-darwin.sh" >/dev/null \
      || { echo "FAIL: osquery/tools/bundle.py could not build the darwin bundle" >&2; return 1; }
    vm_put "$vm" "$ART/bundle-darwin.sh" /tmp/bundle-darwin.sh
  fi
  if [ -n "$ext" ]; then
    start=$(date +%s)
    vm_ssh "$vm" "sudo -n bash /tmp/bundle-darwin.sh --extension '$ext'" > "$ART/$s.json" \
      || { echo "FAIL: the darwin bundle did not run with --extension; see $ART/$s.json" >&2
           return 1; }
  elif [ "$sched" = true ]; then
    start=$(date +%s)
    vm_ssh "$vm" "sudo -n bash /tmp/bundle-darwin.sh --write /tmp/out.json --status /tmp/status.txt >/dev/null && cat /tmp/out.json" > "$ART/$s.json" \
      || { echo "FAIL: the write path did not run in the guest; see $ART/$s.json" >&2; return 1; }
    # Printed so a `projects=timeout:60` is read beside the assertion that follows it.
    vm_ssh "$vm" "cat /tmp/status.txt" > "$ART/$s.status"
    echo "status: $(cat "$ART/$s.status")"
  else
    vm_put "$vm" "$HERE/../osquery/dist/discovery-darwin.sql" /tmp/discovery.sql
    start=$(date +%s)
    vm_ssh "$vm" "sudo -n /usr/local/bin/osqueryi --json < /tmp/discovery.sql" > "$ART/$s.json" \
      || { echo "FAIL: the composed darwin artifact did not run; see $ART/$s.json" >&2; return 1; }
  fi
  local elapsed=$(( $(date +%s) - start ))

  # The rendered match SQL, in the same guest, the same way -- and the parity wrapper over
  # the rows just collected, built on the host because the guest has no python and run in
  # the guest because the host may have no osqueryi. assert_match_sql takes both outputs
  # and runs nothing itself.
  vm_put "$vm" "$HERE/../osquery/dist/agents-darwin.sql" /tmp/agents.sql
  python3 "$HERE/../osquery/test/test_match_sql.py" --wrapper "$ART/$s.json" > "$ART/$s.parity.sql"
  vm_put "$vm" "$ART/$s.parity.sql" /tmp/parity.sql
  vm_ssh "$vm" "sudo -n /usr/local/bin/osqueryi --json < /tmp/agents.sql" > "$ART/$s.agents.json" \
    || { echo "FAIL: osquery/dist/agents-darwin.sql did not run; see $ART/$s.agents.json" >&2; return 1; }
  vm_ssh "$vm" "/usr/local/bin/osqueryi --json < /tmp/parity.sql" > "$ART/$s.parity.json" \
    || { echo "FAIL: the match wrapper did not run; see $ART/$s.parity.json" >&2; return 1; }

  local bytes
  bytes=$(python3 - "$ART/$s.json" <<'EOF' || true
import base64, gzip, json, sys
try:
    doc = json.load(open(sys.argv[1]))
except (json.JSONDecodeError, OSError):
    sys.exit(1)
blob = json.dumps(doc, separators=(",", ":")).encode()
print(len(base64.b64encode(gzip.compress(blob))))
EOF
)
  [ -n "$bytes" ] || { echo "FAIL: osqueryi produced no valid JSON; see $ART/$s.json" >&2; return 1; }

  echo "runtime ${elapsed}s | EA payload ${bytes} bytes gzip+base64"
  if [ "$sched" = true ]; then
    # The write path has no 10s budget: each branch runs under its own bound and reports
    # its own outcome. A `projects=timeout:60` is a FAIL, never a skip -- the walk did not
    # fit, and that is what this run exists to find out.
    grep -q ' projects=ok' "$ART/$s.status" \
      || { echo "FAIL: the projects branch did not report ok: $(cat "$ART/$s.status")" >&2; rc=1; }
  else
    [ "$elapsed" -le 10 ] || { echo "FAIL: runtime ${elapsed}s exceeds the 10s EA budget" >&2; rc=1; }
  fi
  [ "$bytes" -le 30000 ] || { echo "FAIL: payload ${bytes} exceeds the 30000 byte EA budget" >&2; rc=1; }

  # BOTH layers, the same two test/assert.sh runs in CI. run.sh called only assert_counts,
  # so the VM path -- the one that installs real software, and the only reason the VM
  # exists -- never asked the classifier anything. Counts prove each BRANCH still returns
  # rows; whether that evidence resolves to the right agent is a different question, and
  # `classified.must_find` is where it is asked. A scenario could add an agent to
  # must_find, pass here, and have verified nothing.
  #
  # Found by adding five agents to must_find and noticing the run reported ALL PASS
  # without ever printing them.
  assert_counts "$ART/$s.json" "$dir/expected.json" || rc=1
  assert_classified "$ART/$s.json" "$dir/expected.json" || rc=1
  assert_match_sql "$ART/$s.json" "$dir/expected.json" "$HERE/.." \
    "$ART/$s.agents.json" "$ART/$s.parity.json" || rc=1

  # Record WHICH IDENTIFIERS this run actually matched, beside the run in test/artifacts/.
  # Never into test/scenarios/: only CI's collect job adds to the committed observed.json,
  # and a local run names no run id, so nothing it records counts as coverage.
  #
  # Only on success: a failed run's matches are not evidence of anything.
  # The GUEST's OS and arch, not the host's. An identifier is a fact about one build on
  # one platform, and a scenario is the subject rather than the platform -- so the platform
  # travels with the observation instead of multiplying the scenario directories.
  if [ "$rc" -eq 0 ]; then
    local guest_os guest_arch
    guest_os=$(vm_ssh "$vm" "sw_vers -productVersion" 2>/dev/null | tr -d '\r')
    guest_arch=$(vm_ssh "$vm" "uname -m" 2>/dev/null | tr -d '\r')
    python3 "$HERE/../tools/agent_status.py" --record "$ART/$s.json" "$dir" \
      --platform darwin --os "$guest_os" --arch "$guest_arch" \
      --out "$ART/$s.observed.json"
  fi
  echo
  return $rc
}

"$HERE/lint.sh" || { echo "lint failed - fix before burning a VM boot on it" >&2; exit 1; }
vm_require; vm_pull
fails=0; skips=0
run_one() {
  local rc=0
  run_scenario "$1" || rc=$?
  case "$rc" in
    0) ;;
    2) skips=$((skips+1)) ;;   # unrunnable here, not broken
    *) fails=$((fails+1)) ;;
  esac
}
if [ "${1:-}" = "--all" ]; then
  for d in "$HERE"/scenarios/*/; do run_one "$(basename "$d")"; done
else
  run_one "${1:?usage: run.sh <scenario>|--all}"
fi

# Skips are reported alongside passes, never folded into them. A suite that says
# "ALL PASS" while silently skipping the scenario carrying the demo punchline is
# the same silent-zero failure this whole harness exists to prevent.
if [ "$fails" -eq 0 ]; then
  [ "$skips" -eq 0 ] && echo "ALL PASS" || echo "PASS, with $skips scenario(s) SKIPPED"
else
  echo "$fails scenario(s) FAILED, $skips SKIPPED"
fi
exit "$fails"
