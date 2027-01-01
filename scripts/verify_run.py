#!/usr/bin/env python3
"""Re-check a finished run directory from the artifacts, not from the runner's word.

Fails when:
  * a planned flow has no result, or a result has no flow file (did_not_run / phantom);
  * a flow is marked passed but has a failed/unsupported step;
  * a flow is marked passed but its step list is empty (nothing actually ran);
  * a screenshot the record points at is missing, truncated or not a PNG;
  * logcat.txt is missing/empty, or holds a crash the run did not report;
  * the record carries an infrastructure error, or says infrastructure_error:
    a run that could not test has nothing that may count as passed;
  * verdict says passed while any of the above is true.
Exit 0 only if the run is internally consistent and clean.

This is the judge the UI-test job's gate step calls, so the two rules the
harness is built on are enforced here and nowhere else: a step that did not run
is never a pass, and a run that did not happen is never a green job - whatever
report-only says about failing flows.
"""
import json, os, sys

PNG = b"\x89PNG\r\n\x1a\n"


def main(run_dir):
    problems, notes = [], []
    rp = os.path.join(run_dir, "run.json")
    if not os.path.exists(rp):
        print("FAIL: no run.json in %s" % run_dir)
        return 1
    run = json.load(open(rp))

    # A run that could not test is not a run that passed. Both shapes matter:
    # the record says infrastructure_error, or it carries an infra_error with
    # some other verdict bolted on - neither may leave this check green.
    if run.get("infra_error"):
        problems.append("the run could not test: %s" % str(run["infra_error"])[:300])
    if run.get("verdict") == "infrastructure_error":
        problems.append("verdict is 'infrastructure_error': nothing was tested, "
                        "so nothing here can count as passed")

    planned = run.get("planned_flows", [])
    got = [f["flow"] for f in run.get("flows", [])]
    for m in sorted(set(planned) - set(got)):
        problems.append("flow %r was planned and never ran (did_not_run is a failure, not a pass)" % m)
    for g in sorted(set(got) - set(planned)):
        problems.append("result %r has no flow file (phantom result)" % g)

    for f in run.get("flows", []):
        steps = f.get("steps", [])
        if f["status"] == "passed":
            if not steps:
                problems.append("flow %r says passed with 0 steps recorded" % f["flow"])
            bad = [s for s in steps if s["status"] in ("failed", "unsupported")]
            if bad:
                problems.append("flow %r says passed but step %s is %s" % (
                    f["flow"], bad[0].get("step"), bad[0]["status"]))
            if not any(s["status"] == "passed" for s in steps):
                problems.append("flow %r says passed with no passed step" % f["flow"])
        for s in steps:
            if s["status"] == "unsupported":
                notes.append("flow %r: '%s' was unsupported by the driver" % (f["flow"], s["cmd"]))
        for shot in f.get("screenshots", []):
            p = shot if os.path.isabs(shot) else os.path.join(run_dir, shot)
            if not os.path.exists(p):
                problems.append("screenshot missing: %s" % p)
            else:
                head = open(p, "rb").read(8)
                if head != PNG or os.path.getsize(p) < 1024:
                    problems.append("screenshot not a usable PNG: %s" % p)

    log = os.path.join(run_dir, "logcat.txt")
    if not os.path.exists(log) or os.path.getsize(log) < 200:
        problems.append("logcat.txt missing or empty - no device diagnostics were collected")
    else:
        text = open(log, errors="replace").read()
        pkg = run.get("package", "")
        crash_now = ("FATAL EXCEPTION" in text) or ("ANR in " + pkg in text)
        if crash_now and not run.get("crash", {}).get("found"):
            problems.append("logcat holds a crash the run did not report")

    if run.get("verdict") == "passed" and problems:
        problems.append("verdict is 'passed' but the run is not clean")

    print("verify %s: %s" % (run_dir, "CONSISTENT" if not problems else "INCONSISTENT"))
    print("  record verdict: %s (this check is about honesty, not about the tests passing)"
          % run.get("verdict"))
    for p in problems:
        print("  ! " + p)
    for n in notes:
        print("  - " + n)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
