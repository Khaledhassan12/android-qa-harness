# Making the emulator as close to his phone as it honestly can be

No real-device tier exists for us before 14 February 2027 (BrowserStack's
90-day rule; see `docs/real-device-tier.md`). So the emulator carries the
weight, and the honest question is what it can and cannot stand in for.

## What the matrix runs

| what | why | where it is set |
|---|---|---|
| **API 35 and 36** | his Redmi runs Android 15 or 16; a targetSdk 36 app behaves differently there (predictive back, edge-to-edge, notification permission) | `api_level` input, `ci.api_levels` in `apps/<app>.json` |
| **API 30** | the older phone, and the floor the apps still support (TUNE-13 dev, Cairo minSdk 29, JOSEPH minSdk 31) | same |
| **release-signed APK where the repo publishes one** | debug and release differ in signing, debuggability and R8; the release build is what users install, so a UI that only works in debug is a real bug | `apk-variant: release` + `ci.release_apk` in the app config |
| **device profiles** | the settings a phone actually has: animations on (not off), dark mode, Arabic RTL, landscape | `profiles/*.json`, applied before the install and recorded in `run.json` |

Profiles shipped: `phone-default` (animations at 1x, portrait, light, en-US),
`dark-ar-rtl` (dark mode, `ar-EG` locale), `landscape` (rotation locked to
landscape). A profile is a list of `adb shell` commands; a command that fails
makes the run `infrastructure_error`, never a pass.

Animations at 1x is deliberate: `disable-animations: true` makes runs quieter but
hides the class of bug where a transition leaves the screen in the wrong state.

## What the flows exercise, and why each one is on the list

| risk | how the flow reaches it | state |
|---|---|---|
| permissions | Cairo: the nearby-devices dialog on first launch, granted or dismissed optionally | written, unproven |
| notifications | TUNE-13's update prompt arrives as a separate window and covers home; the flows dismiss it only if present | proven |
| storage | Library -> Downloads and Local music; a seeded audio file for the media scan | library proven, media scan unproven |
| media scan | `05-player.yaml` needs a file pushed to the device before the run | draft, needs a seed file |
| back navigation | `06-resilience.yaml`: back from home must not exit; tab -> back -> tab must not pile up | written, unproven |
| rotation | the same flow under `--profile landscape` | written, unproven |
| dark mode | the same flows under `--profile dark-ar-rtl` | written, unproven |
| Arabic RTL | `dark-ar-rtl` sets `ar-EG`; Arabic labels need their own flow once read from `values-ar` | not written |

## What an emulator cannot prove, and will not be claimed

- **His actual ROM.** A Redmi runs HyperOS, not AOSP: its notification
  handling, its own permission dialogs, its battery manager killing background
  services, and its share and install sheets are not on the emulator. JOSEPH's
  own `emulator.yml` notes are already full of this class of problem.
- **The radio.** Calls, SIM, dual-SIM behaviour, real network transitions.
- **Camera, Bluetooth, sensors, thermal throttling, real storage pressure.**
- **The install path users take.** Sideloading a signed release over an older
  build, the package installer's dialogs, the update check against GitHub
  Releases: those are release-time facts and the harness does not touch them.

That is the honest floor until February: the emulator catches what is catchable,
and the list above says what is not.
