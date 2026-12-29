# Running on a real device, at zero cost

Checked against the providers' own pages on 2026-12-29. Numbers are theirs, not
mine.

## What is actually free, in numbers

| provider | free tier | runs on real hardware | runs **Maestro** flows | catch |
|---|---|---|---|---|
| **BrowserStack Open Source** | lifetime, unlimited testing on Live, Automate and Percy; 5 users, 5 parallels | yes, 3,500+ real devices (App Automate: 2,000+ iOS/Android) | **yes** - App Automate documents Maestro natively | for open-source projects only, and it is a programme you apply to, not a plan you click |
| **Firebase Test Lab** (Spark, no billing) | 15 test runs/day: **10 virtual + 5 physical** | yes, 5 physical runs/day | **no** - it runs instrumentation, Robo and Game Loop, not Maestro | deprecated: fully shut down **30 September 2027**; the replacement (Developer Device Platform) **requires billing enabled** |
| **Firebase Test Lab** (Blaze, billing on) | 30 min/day physical, 60 min/day virtual, then $5 and $1 per device-hour | yes | no | same as above, plus a billing account |
| **AWS Device Farm** | 1,000 device minutes, one time, non-renewing (then $0.17/device minute) | yes | **no** - Appium, Espresso, UIAutomator | the free minutes are gone after a few runs; no Maestro |
| **Maestro Cloud** | none - free trial only, length not published | yes | yes | **$250 per device per month** |

Sources:
- Firebase quotas and rates: https://firebase.google.com/docs/test-lab/usage-quotas-pricing (page last updated 2026-12-18)
- Test Lab deprecation and shutdown date: https://firebase.google.com/docs/test-lab/migrate-faq (last updated 2026-12-09)
- BrowserStack open-source programme: https://www.browserstack.com/open-source
- BrowserStack Maestro support: https://www.browserstack.com/docs/app-automate/maestro/get-started/execute-tests
- AWS Device Farm free trial and rate: https://aws.amazon.com/device-farm/pricing/
- Maestro pricing: https://maestro.dev/pricing

## The answer, after the application was actually checked

**No real-device tier is available to us before 14 February 2027.**

- **BrowserStack Open Source: rejected on eligibility, not on merit.** Their
  programme requires the project to be at least 90 days old; TUNE-13 is 43 days
  old, so it becomes eligible on 2027-02-14. A wake is set on that date.
- **No adapter is to be written** for BrowserStack in the meantime: an adapter
  nobody can run is exactly the thing this harness refuses to carry, and the
  workflow says so when someone asks for `target: browserstack`.
- Everything else is either not Maestro (Test Lab: 5 physical runs/day, but
  instrumentation and Robo only, and it shuts down 2027-09-30; Device Farm:
  1,000 one-time minutes, Appium/Espresso only) or not free (Maestro Cloud,
  $250/device/month).

So the emulator is the working path until February, and the work now is making
that emulator as close to his phone as it honestly can be:
`docs/emulator-realism.md`.

Second choice, and the one that needs no application and no account:
**Firebase Test Lab's 5 physical runs a day on the Spark plan** - but it cannot
run a Maestro flow, so using it means rewriting the flows in Espresso or
UIAutomator, and Google shuts Test Lab down on 30 September 2027.

If neither is acceptable, the honest floor is the emulator, and the nearest
paid step is BrowserStack App Automate's own plan or Maestro Cloud at $250 per
device per month - both too large for "money is tight", so the number to put in
front of him is **$0** with BrowserStack Open Source, or **$0** with the
emulator.

For the Firebase **App Testing agent** (Gemini, codeless) and **UI Automator**,
judged separately against the same two rules: `docs/app-testing-agent.md`.

## How the harness switches tier: one line

The flows, the app configs and the report are identical on every tier. What
changes is where the device comes from, which is one input in the caller
workflow:

```yaml
    with:
      target: emulator        # -> browserstack for a real phone
```

- `target: emulator` (implemented, proven): the reusable job boots an AVD on the
  runner and runs `scripts/qa_run.py --driver maestro` against it.
- `target: browserstack` (designed, not implemented): the same job uploads the
  same APK and a zip of `flows/<app>/` to App Automate
  (`POST /app-automate/maestro/v2/app`, `/test-suite`, `/android/build`), polls
  the build, downloads device logs and screenshots, and writes them into the
  same `run.json` + `report.md` shape. The flows are untouched: App Automate
  runs `flows/<app>/` as a suite, with `execute` naming the files.
- `target: firebase-test-lab` is deliberately **not** offered: it would need a
  second copy of every test in Espresso, which is the rewrite this harness
  exists to avoid.

The adapter is not written yet, on purpose: it cannot be tested without an
account, and an untested adapter in the tree is the kind of thing that passes
for working. The workflow refuses `target: browserstack` with a message that
says so, rather than pretending.
