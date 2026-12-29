# Flows, and where every selector comes from

A selector is only worth what its source is worth. Each flow below says where
its text came from, and the one flow with a guess says so at the line.

Legend:
- **observed** - read off a running build (strongest; a screenshot and a
  `uiautomator dump` of that screen exist)
- **code** - read from the repo's own strings.xml or composable (`R.string.x`)
- **guess** - neither; it must be confirmed by a run before anyone counts it

| flow | selectors | source |
|---|---|---|
| `flows/tune13/01-onboarding.yaml` | "What should we call you?", "Next", "Connect your YouTube account", "Skip sign in", "Remind Me Later", "Top Picks for You", "Explore", name field at 50%,73% | **observed** on devDebug 1.18.15 - all of them, and the flow has run green end to end |
| `flows/tune13/02-navigation.yaml` | "Explore", "Chill", "Library", "Playlists", "Search", "Search millions of songs on YouTube Music.", "Home", "Top Picks for You" | **observed** - run green end to end |
| `flows/tune13/03-library.yaml` | "Library", "Downloads", "Local music", "Playlists", "New playlist" | **observed** + **code** (`R.string.downloads`, `local_music`, `playlists`, `new_playlist`). The Local music page is asserted by its screenshot only |
| `flows/tune13/04-settings.yaml` | "Appearance", "About" | **code** (`SettingsSheet.kt`: `R.string.appearance`, `R.string.about`). **Entry point is a guess**: tapping "Switch account" (observed on home) is assumed to open the settings sheet; unconfirmed |
| `flows/tune13/05-player.yaml` | "Local music", "Now playing" | **code** (`R.string.local_music`, `R.string.now_playing`). **DRAFT**: needs a seeded audio file; the first-row position and the media-scan behaviour are unconfirmed |
| `flows/joseph/01-launch.yaml` | "Recordings", "Calls", "Settings", "Language", "No calls in the call log yet." | **code**: `headerparts_recordings`, `headerparts_calls`, `main_settings` (the gear's contentDescription, HeaderParts.kt:163), `settingslist_language`, `calls_no_calls_in_the_call_log`. Never run yet - the first CI run is its proof |
| `flows/cairo/01-launch.yaml` | "Send", "Receive", "Files", "Receive from a nearby device", "Send to a nearby device" | **code** (`tab_send`, `tab_receive`, `tab_files`, `subtitle_receive`, `subtitle_send`). The permission-dialog words "Allow" / "While using the app" are **guess** - Android's own strings, marked optional so a build that does not show the dialog still passes |

Rules that keep this honest:

1. a guessed step carries a `# GUESS` comment in the flow and a row in this
   table, and its flow is not counted as passing until a run executes it;
2. an assertion is on something the previous screen did not also show, or it is
   a screenshot instead - asserting a label that is already on screen passes
   whether or not the tap did anything;
3. every flow clears state first, so no flow depends on another having run;
4. when a flow is proven, its row here moves to **observed** with the run that
   proved it.
