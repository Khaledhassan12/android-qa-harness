# TinyDroid: what it is, and what it can and cannot do here

Read: the project README, its release notes and the v0.11.4 release assets on
GitHub (`zhinea/tinydroid`), then downloaded the Linux build and ran it.

## What it is

A compatibility layer, not an emulator: it runs an app's DEX and its ARM64
native libraries in one process on top of an AOSP 11 (API 30) framework
reimplementation, with no virtual machine and no kernel to boot. The repo was
created on 2026-12-28 and had about 1,140 stars when this was checked; the
release used here is v0.11.4 (published 2026-12-29 02:03 UTC), Linux x86-64
tarball, 37,339,392 bytes. Licence: PolyForm Noncommercial 1.0.0 - free for
personal use, paid for business use. It calls itself experimental.

Its own documented limits: no camera, no Bluetooth, no Google Play or anything
needing it, no 32-bit libraries, no JDWP debugger, one device per computer, and
adb can only tap and read views of apps built debuggable.

## What was verified here, by running it

| Check | Result |
|---|---|
| runs on this machine | yes, after one fix: the binary needs GLIBC 2.39 and the host has 2.35, so it was started through a 2.41 loader with its PT_INTERP patched (it re-executes itself, and `/proc/self/exe` must be the program) |
| appears to adb | `emulator-5554`, product `tinydroid`, Android 11, API 30, `arm64-v8a` |
| install a real app | TUNE-13 `devDebug`, 143,622,447 bytes, installed in a few seconds |
| launch | `am start -W` returns ok, the activity becomes `mResumedActivity`, the process stays up |
| logcat | full app logs, including the app's own `Tune 13` debug lines and a Media3 init line naming the device as `tinydroid` |
| screenshots | `screencap -p` returns a real 720x1280 PNG of the running app |
| read the UI | `uiautomator dump` returns the real tree: "What should we call you?", "Next", the tab bar |
| drive the UI | `input tap` and `input text` work on the debuggable build - the name field took "QA-Bot", Next advanced, home changed |
| memory | about 3-9 MB for the whole system, against gigabytes for an AVD |

## Where it stops: Maestro

Maestro 2.14.0 attaches to the device and starts its driver, and then sees an
empty screen: every hierarchy it reads comes back with one node and no children,
so `assertVisible` fails on text that is on screen at that moment (confirmed by
`uiautomator dump` immediately after, which lists the same text, and by a
screenshot). Tried three ways: `launchApp` with `clearState`, `launchApp` with
`stopApp: false` against an already-running app, and a bare assertion with no
launch. All three: the driver runs, the hierarchy is empty. The probes are kept
in `probes/maestro-on-tinydroid/`.

The likely reason is structural: Maestro's driver is an instrumentation that
runs *inside the app process*, while the window belongs to TinyDroid's own
process, so the accessibility tree the driver can see is empty. `uiautomator
dump`, started from adb in its own process, sees the window fine.

## Verdict

- as the CI gate: **no**. It cannot host Maestro, it is one day old, it takes one
  device per machine, and its licence is noncommercial - a gate built on it
  would be a gate that cannot run the tool the requirement names.
- as a local convenience: **yes**, with the adb driver. It is the only way to
  exercise an APK on this machine at all, and it is good at it: fast, tiny, and
  honest about what it does not support.

So: Maestro on a real emulator in CI, the adb driver where no emulator can run.
The flow files are the same either way.
