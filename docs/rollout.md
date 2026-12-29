# Rollout: which repo, in what order, and why

## The two things to settle first

**TinyDroid is real but it is not the CI answer.** It exists, it runs, and this
harness drove TUNE-13 on it - but it is a one-day-old compatibility layer, not
an emulator, and Maestro's driver cannot attach to it. Evidence and limits:
`docs/tinydroid.md`. So it is kept as a local convenience, never as the gate.

**The practical target is a per-repo GitHub Actions job.** Reasons, in order:

1. the runner has `/dev/kvm`, so the emulator is hardware-accelerated; this
   machine has no `/dev/kvm`, one vCPU and 2 GB, where an emulator cannot boot;
2. the job runs on the APK the build just produced, which is the requirement
   ("after every build"), with no second machine to keep in sync;
3. the minutes are free on public repos, and the report is an artifact with the
   run's screenshots and logcat attached;
4. the alternative - a local emulator on his laptop - needs the AVDs, the SDK
   and the KVM rights present on whatever machine he happens to use, which is
   exactly what made the December 12 emulator work so painful.

## Fastest repo to prove it end to end

**TUNE-13**, and it is already proven as far as this environment allows:

- its own `debug-apk.yml` publishes a debuggable `devDebug` APK, so the harness
  never has to build anything to test the app - the artifact is the input;
- a debuggable APK is the one thing devices like TinyDroid will accept adb input
  on, so it is the only variant that can be driven locally at all;
- the app launches and its whole first-run path works under adb.

In CI the cheapest first run is **Cairo** (7 MB repo, two modules, `build.yml`
already builds debug variants, no signing secrets needed for a debug APK), so
Cairo is where the first *workflow* run should happen. TUNE-13 stays the
reference for the flows themselves.

## Order

| # | repo | what is already there | what it needs | when it blocks |
|---|---|---|---|---|
| 1 | Cairo | `build.yml` builds debug + release | add the caller workflow, `apps/cairo.json`, two flows (home, navigation) | after a week green |
| 2 | TUNE-13 | `debug-apk.yml` publishes `devDebug` | caller workflow; flows already written here | after a week green |
| 3 | JOSEPH | `emulator.yml` already boots AVDs and runs `tools/emulator_checks.py`, merge-gated since Dec 8 | keep it; add Maestro flows for the screens its python checks only assert by intent | already blocks - do not regress it |
| 4 | Cooper | `android.yml` + release APKs, incl. an `x86` build | caller workflow; flows for the project list and the AI chat screen | after a week green |
| 5 | WIFX, Suger, Al-Latife, Agora, Benzoloader | build workflows only | one flow each: launch + the main screen + the core action | after a week green |
| - | BlackSite 13 | Godot (GDScript), not Android | nothing - it is out of scope for this harness | - |

Anything new: copy `templates/caller.yml`, add `apps/<app>.json` and one flow,
run it once by hand. That is the whole adoption.

## Blocking policy

Report-only until the same job has been green for a week on that repo, then flip
`report-only: false`. He lost a day to emulator flakiness on Dec 12; a gate that
cries wolf is worse than no gate, and the report is useful on day one either way.

Two rules keep it honest while it is report-only:

- a run that could not test (no device, install failed) reports
  `infrastructure_error`, never `passed`;
- a flow that did not execute is `did_not_run`, and that is a failure.
