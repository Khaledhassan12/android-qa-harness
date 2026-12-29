// Drop into: phone/src/test/kotlin/cairo/mother/worlds/phone/DialogScreenshotTest.kt
// It renders a dialog that actually ships (InfoAlert, SettingsComponents.kt) on
// the JVM: no device, no emulator, about a second.
package cairo.mother.worlds.phone

import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w411dp-h891dp-xxhdpi")
class DialogScreenshotTest {

    @get:Rule
    val compose = createComposeRule()

    @Test
    fun infoAlert() {
        compose.setContent {
            MaterialTheme {
                InfoAlert(
                    title = "Cairo",
                    text = "The transfer stopped because the other device went to sleep. " +
                        "Start it again from Send, and keep both screens on until it finishes.",
                    onDismiss = {},
                )
            }
        }
        compose.onRoot().captureRoboImage("src/test/snapshots/dialog_info_alert.png")
    }
}
