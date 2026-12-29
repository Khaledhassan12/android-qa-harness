# Firebase App Testing agent, and UI Automator: judged against our two rules

Read from Google's own docs on 2026-12-29:
https://firebase.google.com/docs/app-distribution/android/app-testing-agent
(page last updated 2026-12-03) and the App Distribution CLI pages it links.

## What it is today

A **preview** feature of App Distribution: Gemini in Firebase drives the app
from a natural-language test case. You write goals and a "final screen
assertion" (YAML in the repo, or test cases in the console); the agent decides
where to tap, scroll and type, then judges whether the assertion held.

| question | answer from Google's docs |
|---|---|
| status | **Preview.** "Not subject to any SLA or deprecation policy and may receive limited or no support." Opt-in from the Firebase console is required |
| devices | physical **and** virtual: `--test-devices "model=tokay,version=36,locale=en,orientation=portrait;..."` |
| cost | **free during preview** within a quota: **200 tests per month, per Firebase project**. Two cases on two devices counts as 4 tests |
| CI | **yes** - `firebase apptesting:execute --app=... --test-dir=... app-debug.apk`, blocking by default and exiting non-zero if a test fails, `--test-non-blocking` for fire-and-forget; service-account or `login:ci` auth |
| evidence | Test Results dialog with issues, **screenshots**, and the actions the agent took; "View artifacts" for videos, logs and Cloud artifacts; an "agent view" of the elements it could detect. A custom `--results-bucket` needs a billing-enabled project |
| per-test limit | **5 minutes**, then it is cut off and counted as a failure |
| actions it can take | tap, enter text, swipe, long press, drag-and-drop, back, wait - nothing else |
| known weaknesses | takes different actions for the same input; will not scroll to reveal off-screen elements without a hint; cannot count repetitions reliably; blind on `FLAG_SECURE` screens |

## UI Automator

Not new here: the harness's `--driver adb` already drives the device through
UI Automator - `uiautomator dump` for the accessibility tree, `adb shell input
tap/text` for the actions - which is how the TUNE-13 proof run was executed
end to end. Maestro's own Android driver sits on the same framework (its logs
show `UiDevice`), so choosing "UI Automator" as the approach is what we already
do in the fallback path; it is not a third option.

## Against the two requirements

**1. Runs after every build, without him.** Yes, technically: CLI + service
account in the workflow. But the quota decides: 200 tests/month per project.
Five flows on two devices is 10 tests per build, so **20 builds a month** before
it stops. A repo that builds twenty times in a week is over budget, and asking
Firebase Support for more is a human step.

**2. A step that did not run must never count as passed.** This is where it
does not meet the bar. Its verdict is a model's judgement of a natural-language
final-screen assertion, not a record of which steps executed. Google says
plainly that the agent "will sometimes take different actions while still
following the same instructions", and its own report is a summary plus
screenshots. There is no per-step machine result that `verify_run.py` could
re-check the way it re-checks a Maestro JUnit record. It produces evidence for a
human to inspect, which is useful - but "did step 4 actually happen" is answered
by trusting the model.

## Verdict

**Complement, not replacement, and not yet.** Use it for the screens we have no
flow for - a new feature's first exploratory pass, a natural-language "open the
player and start a song" smoke test on a physical Pixel - where a model's
judgement is better than nothing and free is the right price. Keep the gate on
Maestro: deterministic steps, a machine-readable record, and a verifier that
fails when a flow did not run.

Revisit when it leaves preview (an SLA and a deprecation policy) and when the
quota is large enough for per-build runs, or when its results become
machine-readable per step rather than a summary.

## What adopting it would look like, if he wants it

`apps/<app>.json` gains an `app_testing_agent` block (Firebase app id, test
dir, devices), `firebase apptesting:execute` runs as a third tier beside
`emulator` and `browserstack`, its artifacts land in the same run directory,
and the report links them. The Maestro flows stay exactly as they are: the two
formats describe the same journeys and can be kept side by side.
