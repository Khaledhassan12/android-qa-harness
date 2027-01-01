#!/usr/bin/env bash
# The one command the UI-test job runs once the emulator is up.
#
# Why this file exists: reactivecircus/android-emulator-runner runs EVERY LINE
# of its `script:` input as its own `sh -c`. A command continued with trailing
# backslashes is therefore cut at the first newline - on Cairo run 52509849775
# the harness was invoked with no arguments at all, argparse exited 2, no
# run.json was written, the upload step had nothing to upload, and the job went
# green because it is report-only. One line in the workflow, all of the shell in
# here, and the harness gets its arguments.
#
# Usage: ci_step.sh <app> <out-dir> [profile]
#   app      apps/<app>.json in this repo, and flows/<app>/
#   out-dir  where the record, logcat and screenshots go (also the artifact path)
#   profile  profiles/<name>.json, default phone-default
set -uo pipefail

app="${1:-}"
out="${2:-}"
profile="${3:-phone-default}"

die() {
  echo "::error title=QA harness::$*"
  echo "harness did not start: $*" >&2
  exit 2
}

[ -n "$app" ] || die "no app key given (expected: ci_step.sh <app> <out-dir> [profile])"
[ -n "$out" ] || die "no output directory given (expected: ci_step.sh <app> <out-dir> [profile])"

root="${GITHUB_WORKSPACE:-$PWD}"
cd "$root" || die "cannot enter $root"
qa="$root/.qa"
[ -f "$qa/scripts/qa_run.py" ] || die "harness checkout missing at $qa (scripts/qa_run.py not found)"
[ -f "$qa/apps/$app.json" ] || die "no apps/$app.json in the harness"

mkdir -p "$out" || die "cannot create $out"

# A record must exist even if the harness dies. Without one the artifact step
# has nothing to upload and the run cannot be judged; with one, a crash is an
# infrastructure error that verify_run.py fails on, instead of a silence that
# report-only turns green.
python3 - "$out" "$app" <<'PYEOF'
import json, os, sys, time
out, app = sys.argv[1], sys.argv[2]
p = os.path.join(out, "run.json")
if not os.path.exists(p):
    json.dump({
        "app": app, "package": None, "driver": "maestro",
        "verdict": "infrastructure_error",
        "infra_error": "the harness never wrote a record of its own: qa_run.py did not reach the end of the run",
        "flows": [], "planned_flows": [],
        "crash": {"found": False, "excerpt": []},
        "device": {}, "apk": {}, "profile": None,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "finished_at": None,
        "note": "placeholder written before the run so a crashed run cannot look like a pass",
    }, open(p, "w"), indent=2)
PYEOF

apk="$(find apk -name '*.apk' 2>/dev/null | head -1)"
if [ -z "$apk" ]; then
  python3 - "$out" <<'PYEOF'
import json, os, sys
p = os.path.join(sys.argv[1], "run.json")
r = json.load(open(p))
r["infra_error"] = "no APK in apk/ - the build job's artifact did not arrive, so nothing could be installed"
json.dump(r, open(p, "w"), indent=2)
PYEOF
  die "no APK under apk/ - nothing to install"
fi

echo "app: $app   profile: $profile   apk: $apk   out: $out"

rc=0
python3 "$qa/scripts/qa_run.py" \
  --config "$qa/apps/$app.json" \
  --driver maestro \
  --profile "$profile" \
  --apk "$apk" \
  --out "$out" 2>&1 | tee "$out/harness.log"
rc=${PIPESTATUS[0]}

if [ -f "$out/run.json" ] && [ -n "${GITHUB_OUTPUT:-}" ]; then
  verdict=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('verdict',''))" "$out/run.json" 2>/dev/null)
  if [ -n "$verdict" ]; then
    echo "verdict=$verdict" >> "$GITHUB_OUTPUT"
  fi
fi

echo "harness exit: $rc (the gate step judges the record, not this number)"
exit "$rc"
