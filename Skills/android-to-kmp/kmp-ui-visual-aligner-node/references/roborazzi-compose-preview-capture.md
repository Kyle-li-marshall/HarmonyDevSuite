# Roborazzi Compose Preview Capture Pattern

Use this reference when a KMP target does not already have an automated screenshot capture path.

## Gradle Setup

Add repositories if missing:

```kotlin
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
```

Add version catalog entries:

```toml
[versions]
robolectric = "4.16.1"
roborazzi = "1.64.0"

[libraries]
androidx-test-core = { module = "androidx.test:core", version = "1.7.0" }
androidx-test-runner = { module = "androidx.test:runner", version = "1.7.0" }
compose-ui-test-junit4 = { module = "androidx.compose.ui:ui-test-junit4", version.ref = "compose" }
compose-ui-test-manifest = { module = "androidx.compose.ui:ui-test-manifest", version.ref = "compose" }
robolectric = { module = "org.robolectric:robolectric", version.ref = "robolectric" }
roborazzi = { module = "io.github.takahirom.roborazzi:roborazzi", version.ref = "roborazzi" }
roborazzi-compose = { module = "io.github.takahirom.roborazzi:roborazzi-compose", version.ref = "roborazzi" }

[plugins]
roborazzi = { id = "io.github.takahirom.roborazzi", version.ref = "roborazzi" }
```

Apply the plugin and dependencies in the Android/KMP module:

```kotlin
plugins {
    alias(libs.plugins.roborazzi)
}

kotlin {
    sourceSets {
        androidUnitTest.dependencies {
            implementation(libs.junit)
            implementation(libs.androidx.test.core)
            implementation(libs.androidx.test.runner)
            implementation(libs.androidx.testExt.junit)
            implementation(libs.compose.ui.test.junit4)
            implementation(libs.robolectric)
            implementation(libs.roborazzi)
            implementation(libs.roborazzi.compose)
        }
        commonTest.dependencies {
            implementation(libs.kotlin.test)
        }
    }
}

android {
    testOptions {
        unitTests {
            isIncludeAndroidResources = true
        }
    }
}

dependencies {
    debugImplementation(libs.compose.ui.test.manifest)
}
```

Register a stable node task and prevent Gradle from reusing stale screenshot-test outputs:

```kotlin
tasks.register("recordA2kPreviewScreenshots") {
    group = "verification"
    description = "Record deterministic Android Compose screenshots for A2K visual parity checks."
    dependsOn("recordRoborazziDebug")
}

tasks.configureEach {
    if (name == "testDebugUnitTest" || name == "recordRoborazziDebug") {
        outputs.upToDateWhen { false }
        outputs.cacheIf { false }
    }
}
```

Run from a clean state:

```bash
./gradlew :<module>:clean :<module>:recordA2kPreviewScreenshots
```

## Screenshot Test Template

```kotlin
package your.package

import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(AndroidJUnit4::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w393dp-h852dp-xxhdpi")
class A2kPreviewScreenshotTest {
    @get:Rule
    val composeRule = createComposeRule()

    @Test
    fun homePhone() {
        composeRule.setContent {
            App()
        }

        composeRule.waitUntil(timeoutMillis = 5_000) {
            composeRule.onAllNodes(hasText("Stable visible text"))
                .fetchSemanticsNodes()
                .isNotEmpty()
        }

        composeRule.onRoot().captureRoboImage(
            filePath = "build/outputs/a2k-preview-screenshots/home_phone.png",
        )
    }
}
```

## Notes

- Prefer `sdk = [35]` when the local Java runtime is 17. Android SDK 36 may require Java 21 in Robolectric.
- If `@Preview` functions already exist, mirror their states as explicit tests. Do not depend on Android Studio Preview export.
- Use app entrypoints for realistic end-to-end visuals, and screen-level Composables for hard-to-reach states.
- Record the chosen qualifiers in the node report so Android reference screenshots can be matched by viewport.

