# The toolchain: what is on, what each catches, what it costs

Built around one rule: a tool earns its place only if its findings change what
ships. Everything here runs on every build, from CI, with no device and no
input from him, and lands in the same run as the UI tests.

## On

| tool | what it catches that we would otherwise miss | cost | needs in the repo |
|---|---|---|---|
| **Roborazzi** (JVM screenshots) | a screen or a dialog rendered wrong - the class of bug that shipped unseen today because the dialog could not be photographed | ~1 s per screen after a cached first run; no device | plugin + test deps + `isIncludeAndroidResources`, and tests under `app/src/test/` |
| **Detekt, gate rules only** | swallowed and over-broad exception handling, coroutine mistakes, a handful of complexity ceilings | ~1 min | one Gradle line + `config/detekt-gate.yml` from here |
| **Android Lint as a gate** | the platform-level defects only Lint knows: manifest mistakes, API-level misuse, missing permissions, resource problems | 2-4 min | `lint { baseline = file("lint-baseline.xml") }`, baseline generated once |
| **gitleaks** | a key or token committed to a public repo - his repos are all public, so this one is not optional | seconds | nothing; the action runs as-is |

## The numbers, from a real run today (Cairo, 2026-12-29)

- **gitleaks 8.30.1** on the whole repo: 0 findings, 1.98 MB scanned in 269 ms. Clean, and now it stays clean on every push.
- **detekt 1.23.8, default rules** on `core/` + `phone/`: **2,237 findings** - 1,753 style, 162 naming, 296 complexity, 22 exceptions, 4 empty blocks. That is the "347-error backlog" in one number, and it is why the default rules are not the gate.
- **detekt with `config/detekt-gate.yml`**: **73 findings** - the 22 exception findings survive (17 `TooGenericExceptionCaught`, all in network and file-transfer paths: `WifiTransferTransport.kt`, `FileSaver.kt`), plus 51 complexity ceilings. Those 17 are the ones worth a human's time: a swallowed exception in a transfer path is how "the file never arrived" hides.
- Day one on an existing repo the gate uses a committed baseline, so it fails only on findings a change introduces: `./gradlew detekt -Pdetekt.baseline=detekt-baseline.xml`.

## Left out, deliberately

| tool | why not |
|---|---|
| **ktlint / spotless as a gate** | Cairo alone has 1,753 style findings and 162 naming ones. A style gate on day one is a wall, not a signal; formatting belongs to format-on-save in the editor. |
| **Paparazzi** | still an alpha of 2.0 (2.0.0-alpha06, 2026-12-18), tight coupling to AGP and LayoutLib (alphas need Java 21), no interactions, and Composables must live in a library module - which blocks TUNE-13's multiplatform setup and any dialog inside an app module. Roborazzi covers the same ground without those limits. |
| **Google's Compose Preview Screenshot Testing** | not left out forever: it is the cheapest thing to add next, because it is built into AGP and renders existing `@Preview`s. It cannot click before capturing, so it does not cover today's dialog case; add it beside Roborazzi once the previews exist. |
| **Dependency scanning beyond GitHub's** | `dependency-review` on pull requests and Dependabot alerts are free on public repos and need no minutes; a paid scanner adds nothing for an app with no commercial dependencies. |
| **Mutation testing, coverage gates, Sonar** | minutes-heavy, and coverage numbers on a UI app do not tell anyone what to fix. |

## Where each runs

- `.github/workflows/android-quality.yml` - the reusable job: `secrets`,
  `detekt`, `lint`, `screenshots`, each `report-only` until a repo opts in.
- `.github/workflows/android-ui-tests.yml` - the emulator run, unchanged.
- A repo's single caller workflow can call both.

## Cairo: the first real adoption

`patches/cairo-roborazzi/` holds the three edits and the test, ready to apply:
versions in `gradle/libs.versions.toml`, a plugin + test deps +
`isIncludeAndroidResources` in `phone/build.gradle.kts`, and
`DialogScreenshotTest.kt` rendering `InfoAlert` - a dialog that ships - on the
JVM. `callers/cairo.yml` now also calls the quality workflow.

The order matters and is in that README: the first CI run records the golden and
uploads the PNG, the PNG is committed, and only then does the input flip from
`recordRoborazziDebug` to `verifyRoborazziDebug`. Recording on a Mac and
verifying on Linux never matches.

## What the first CI run taught (run 52498009097, Cairo, 2026-12-29)

The first real run failed at the "install, test, collect" step while the build
job succeeded (APK `cairo-debug`, 15.7 MB, uploaded) and every earlier step -
KVM, Maestro, JDK - passed. The likely cause is in the harness, not the app:
`qa_run.py` imports PyYAML at start-up and a bare runner image does not
guarantee it, so the script exits before writing `run.json`; the report artifact
then uploads nothing. Fixed in the workflow: `pip install pyyaml` before the
run, `continue-on-error` on the run step so `report-only` really means
report-only (it was only on the verify step), and a "Say the verdict out loud"
step that prints each flow's status as a workflow notice whether the run
succeeded or not - so the next failure is readable from the run page instead of
guessed at.

## Honest limits

- Roborazzi and Lint cannot run in this environment: no Android SDK, 1 vCPU,
  2 GB. They are wired and their costs are estimated from their own
  documentation and release notes, not measured here. Detekt and gitleaks were
  measured, above, on a real clone of Cairo.
- Robolectric's first `android-all` download is tens of megabytes; on a cold
  runner it is the slowest part of the screenshot job.
- Goldens recorded on macOS will not match a Linux runner; record them in CI.
