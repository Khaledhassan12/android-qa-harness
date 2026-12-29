# android-qa-harness

The standing way every Android app here gets tested after a build: install the
APK on a device, drive the UI, keep the evidence, and report. It lives outside
the apps. No app's code, Gradle files, resources or features are touched by it.

## What a run does

1. waits for the device and records what it is (model, Android version, API);
2. installs the APK the build produced (`adb install -r -g`) and records its sha256;
3. clears logcat, launches the app with `am start -W`, and refuses to continue
   unless the app really came to the foreground;
4. runs every flow in `flows/<app>/` (Maestro in CI, the adb driver locally);
5. collects the full logcat, a crash scan, and a screenshot before and after
   every tap;
6. writes `run.json`, `report.md`, `logcat.txt` and `screenshots/`;
7. exits 0 only when every planned flow ran and passed and no crash was logged.

## The honesty rules

A step that did not run is not a pass. This is enforced in code, not in prose:

| Situation | Result |
|---|---|
| a flow file in `flows/<app>/` has no result | `did_not_run`, run FAILS |
| the driver cannot execute a command in a flow | step `unsupported`, flow FAILS |
| an assertion could not find its element | step `failed`, flow FAILS |
| a tap found nothing and was not marked optional | step `failed`, flow FAILS |
| the app logged `FATAL EXCEPTION` or an ANR | run FAILS even if all flows passed |
| the device or the APK was the problem | verdict `infrastructure_error`, exit 2, never a pass |

`scripts/verify_run.py` re-checks a finished run **from its artifacts** - flow
list against results, every screenshot present and a real PNG, logcat present
and scanned again - so a green run.json cannot stand on its own if the evidence
is not there. CI runs it as its own step.

## Layout

```
apps/<app>.json          package, launcher activity, flows dir, CI build facts
flows/<app>/*.yaml       Maestro flows - the single source of truth for UI tests
scripts/qa_run.py        install, drive, collect, report   (--driver maestro|adb)
scripts/verify_run.py    the second pair of eyes on a finished run
templates/caller.yml     what a repo adds: one workflow file, nothing else
callers/<repo>.yml       the same file, filled in for a repo - copy, do not edit
docs/flows.md            every flow and where each selector came from
docs/emulator-realism.md what the emulator stands in for, and what it cannot
docs/toolchain.md        the rest of the toolchain: what is on, what it catches, what it costs
config/detekt-gate.yml   the detekt rules that gate, and the ones that do not
scripts/screenshot/      Roborazzi setup, and the dialog test that would have caught today's bug
profiles/*.json          device settings a run applies first (dark, RTL, landscape)
.github/workflows/       the reusable job every repo calls
docs/rollout.md          per-repo plan, order and what is proven where
docs/tinydroid.md        what TinyDroid turned out to be, with the evidence
```

## Adding a repo

1. add `apps/<app>.json` and `flows/<app>/` here;
2. copy `templates/caller.yml` into the repo as `.github/workflows/ui-tests.yml`,
   set the artifact name and the app key;
3. run it once by hand (`workflow_dispatch`). It reports, it does not block.

## Running locally, on any device you have

```bash
adb devices                                    # a phone, an emulator, or TinyDroid
python3 scripts/qa_run.py --config apps/tune13.json \
    --driver adb --device emulator-5554 \
    --apk path/to/app-dev-debug.apk --out runs/$(date +%FT%T)
python3 scripts/verify_run.py runs/2026-12-29T12-00-00
```

No emulator on the machine (no `/dev/kvm`)? `scripts/local-tinydroid.sh start`
brings up TinyDroid as a local adb device, with the two fixes it needs baked in.

`--driver adb` interprets the same Maestro flow files with `uiautomator dump` +
`input tap`, for devices where Maestro's driver cannot attach (see
docs/tinydroid.md). It reads every window the device reports, while Maestro
reads the focused window - so a flow that passes locally can still fail in CI,
never the other way round.

## What it does not do

- it does not sign in to anything: flows must work on a fresh install;
- it does not judge pixels: assertions are on the accessibility tree, plus the
  screenshots kept as evidence for a human;
- it does not touch the app's build. The APK is an input.
