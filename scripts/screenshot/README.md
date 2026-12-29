# JVM screenshots, no device, no emulator

Roborazzi, chosen over Paparazzi. The reasons, measured today:

| | Roborazzi 1.84.0 | Paparazzi 2.0.0-alpha06 |
|---|---|---|
| last release | 2026-12-25 (about weekly) | 2026-12-18, still an **alpha** of 2.0 |
| what renders | Robolectric Native Graphics: the real Android framework on the JVM | LayoutLib, Android Studio's preview renderer |
| app module | works in `com.android.application` | Composables need a `com.android.library` module |
| interactions | yes - click, scroll, then capture | no, static states only |
| coupling to AGP | none: it is a Robolectric test | tight: the renderer moves with AGP and the SDK, and 2.0 alphas need Java 21 |
| our repos | Cairo AGP 9.1.1, JOSEPH AGP 9, TUNE-13 AGP 8.10.1 + Compose Multiplatform | the library-module rule alone blocks TUNE-13 and any dialog inside an app module |

Google's own Compose Preview Screenshot Testing is the third option: built into
AGP, renders `@Preview`s with LayoutLib, cheapest to adopt if the screens
already have previews. It is worth adding *beside* Roborazzi later, not instead:
it cannot click before capturing, which is exactly the dialog-after-a-tap case
that went unseen today.

## What it costs

- No device and no emulator: it is a JVM unit test, so it runs on a free GitHub
  runner in the same job as everything else.
- First run downloads Robolectric's `android-all` jar (tens of MB, cached by
  Gradle afterwards); after that a screen takes a second or two, so twenty
  screenshots is roughly a minute of build time.
- Goldens must be recorded on the same OS as CI: record them on Linux (or in CI
  itself), never on a Mac, or every run will differ on font rasterisation.

## What it needs in a repo (and what it does not touch)

It does not touch `app/src/main` - not one line of app code. It adds:

1. a plugin and test dependencies in the module's `build.gradle.kts`;
2. `testOptions.unitTests.isIncludeAndroidResources = true` in the `android {}` block;
3. tests under `app/src/test/kotlin/...`, which is a test source set.

If even the build file must stay untouched, the only alternative is a separate
`:screenshots` module that depends on the app's UI code - which for an
application module is not possible without moving the UI into a library. So the
three items above are the price of a device-free screenshot, and they are all
outside app code.

## The exact lines

`gradle/libs.versions.toml`:

```toml
[versions]
roborazzi = "1.84.0"
robolectric = "4.16"
[plugins]
roborazzi = { id = "io.github.takahirom.roborazzi", version.ref = "roborazzi" }
[libraries]
roborazzi = { module = "io.github.takahirom.roborazzi:roborazzi", version.ref = "roborazzi" }
roborazzi-compose = { module = "io.github.takahirom.roborazzi:roborazzi-compose", version.ref = "roborazzi" }
robolectric = { module = "org.robolectric:robolectric", version.ref = "robolectric" }
compose-ui-test-junit4 = { module = "androidx.compose.ui:ui-test-junit4" }
```

`app/build.gradle.kts`:

```kotlin
plugins {
    alias(libs.plugins.roborazzi)
}

android {
    testOptions {
        unitTests.isIncludeAndroidResources = true
    }
}

dependencies {
    testImplementation(libs.roborazzi)
    testImplementation(libs.roborazzi.compose)
    testImplementation(libs.robolectric)
    testImplementation(libs.compose.ui.test.junit4)
    testImplementation(platform(libs.compose.bom))
}
```

Record the goldens once, on Linux: `./gradlew :app:recordRoborazziDebug`.
In CI, and in the harness: `:app:verifyRoborazziDebug`.

## The test that would have caught today's dialog

`scripts/screenshot/DialogScreenshotTest.kt.template` - copy it into
`app/src/test/kotlin/<package>/`, fix the package and the composable name, and
record. It renders the dialog on the JVM in about a second, with no device and
no emulator, which is the whole point: the dialog that shipped unseen today
could not be photographed after five emulator attempts, and this needs none.
