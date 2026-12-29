# Cairo: add JVM screenshots (Roborazzi), one commit

Nothing under `app/src/main` (or `phone/src/main`) changes. Three edits, all
outside app code:

### 1. `gradle/libs.versions.toml`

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

### 2. `phone/build.gradle.kts`

```kotlin
plugins {
    // ... the three already there ...
    alias(libs.plugins.roborazzi)
}

android {
    // ... inside the existing android { } block ...
    testOptions {
        unitTests.isIncludeAndroidResources = true   // InfoAlert reads R.string.action_ok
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

### 3. `phone/src/test/kotlin/cairo/mother/worlds/phone/DialogScreenshotTest.kt`

`DialogScreenshotTest.kt` from this directory. It renders `InfoAlert` - a dialog
that ships - on the JVM.

### Then, once

```bash
./gradlew :phone:recordRoborazziDebug     # on Linux, or in CI; writes phone/src/test/snapshots/*.png
```

Commit the PNG. That file is the golden. From then on the CI job runs
`:phone:verifyRoborazziDebug` and fails on a pixel difference, uploading both
the new render and the diff.

### Order of the first two CI runs

1. `screenshot-task: :phone:recordRoborazziDebug` - records and uploads the PNG.
2. commit that PNG, then flip the input to `:phone:verifyRoborazziDebug`.

Recording on a macOS laptop and verifying on a Linux runner will never match:
font rasterisation differs. Record in CI or on Linux.

### Why this exact dialog

`InfoAlert` is `internal` in the app module, which a test in the same module can
see, and it is the kind of screen that reaches a phone unseen: a dialog behind a
failure path, not on the main journey.
