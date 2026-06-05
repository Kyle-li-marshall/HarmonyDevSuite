# HarmonyOS KMP Foundation Libraries

Snapshot: 2026-05-31.

Use this file during dependency resolution when a migration target includes HarmonyOS/OpenHarmony. It is a compact version knowledge base: map a required capability to a known HarmonyOS-capable Gradle coordinate and version.

## Maven Repositories

```kotlin
maven("https://maven.eazytec-cloud.com/nexus/repository/maven-hw/")
maven("https://maven.eazytec-cloud.com/nexus/repository/maven-public/")
```

Add these only if the target project does not already define the required repositories.

## Rules

- Prefer the target project's existing dependencies if they already compile for HarmonyOS.
- If a dependency does not support HarmonyOS, use the coordinate and version from this file.
- Do not use CPF-KMP-CMP branch names as Gradle versions.
- Keep dependency changes minimal and scoped to required capabilities.

## Core

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Kotlin | `org.jetbrains.kotlin.multiplatform` / Kotlin plugins | `2.2.21-0.2.0` |
| Compose Multiplatform | `org.jetbrains.compose` | `1.9.2-0.2.0` |
| Compose export | `org.jetbrains.compose.export:export` | `1.9.2-0.2.0` |
| Coroutines | `org.jetbrains.kotlinx:kotlinx-coroutines-core` | `1.10.2-0.2.0` |
| Coroutines test | `org.jetbrains.kotlinx:kotlinx-coroutines-test` | `1.10.2-0.2.0` |
| AtomicFu | `org.jetbrains.kotlinx:atomicfu` | `0.31.0-0.2.0` |
| Date/time | `org.jetbrains.kotlinx:kotlinx-datetime` | `0.7.1-0.2.0` |
| Immutable collections | `org.jetbrains.kotlinx:kotlinx-collections-immutable` | `0.4-0.2.0` |
| Kotlinx IO core | `org.jetbrains.kotlinx:kotlinx-io-core` | `0.9.0-0.2.0` |
| Kotlinx IO bytestring | `org.jetbrains.kotlinx:kotlinx-io-bytestring` | `0.9.0-0.2.0` |
| UUID | `com.benasher44:uuid` | `0.8.4-0.2.0-01` |
| Okio | `com.squareup.okio:okio` | `3.16.4-0.2.0` |

## Serialization

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Serialization core | `org.jetbrains.kotlinx:kotlinx-serialization-core` | `1.9.1-0.2.0` |
| Serialization JSON | `org.jetbrains.kotlinx:kotlinx-serialization-json` | `1.9.1-0.2.0` |
| Serialization JSON IO | `org.jetbrains.kotlinx:kotlinx-serialization-json-io` | `1.9.1-0.2.0` |
| Serialization Protobuf | `org.jetbrains.kotlinx:kotlinx-serialization-protobuf` | `1.9.1-0.2.0` |

## Network

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Ktor client core | `io.ktor:ktor-client-core` | `3.3.3-0.2.0` |
| Ktor client CIO | `io.ktor:ktor-client-cio` | `3.3.3-0.2.0` |
| Ktor client logging | `io.ktor:ktor-client-logging` | `3.3.3-0.2.0` |
| Ktor content negotiation | `io.ktor:ktor-client-content-negotiation` | `3.3.3-0.2.0` |
| Ktor serialization JSON | `io.ktor:ktor-serialization-kotlinx-json` | `3.3.3-0.2.0` |
| Ktor websockets | `io.ktor:ktor-client-websockets` | `3.3.3-0.2.0` |
| Ktor server core | `io.ktor:ktor-server-core` | `3.3.3-0.2.0` |
| Ktor server CIO | `io.ktor:ktor-server-cio` | `3.3.3-0.2.0` |

## UI And Resources

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Coil image loading | `io.coil-kt.coil3:coil` | `3.3.0-0.2.0` |
| Coil Ktor networking | `io.coil-kt.coil3:coil-network-ktor3` | `3.3.0-0.2.0` |
| Coil GIF | `io.coil-kt.coil3:coil-gif` | `3.3.0-0.2.0` |
| Lottie animation | `io.github.alexzhirkevich:compottie` | `2.0.2-0.2.0-01` |
| Lottie network | `io.github.alexzhirkevich:compottie-network` | `2.0.2-0.2.0-01` |
| Lottie resources | `io.github.alexzhirkevich:compottie-resources` | `2.0.2-0.2.0-01` |
| Blur effects | `dev.chrisbanes.haze:haze` | `1.7.2-0.2.0` |
| Moko resources | `dev.icerock.moko:resources` | `0.26.0-0.2.0` |
| Moko MVVM core | `dev.icerock.moko:mvvm-core` | `0.16.1-0.2.0-01` |
| Moko MVVM state | `dev.icerock.moko:mvvm-state` | `0.16.1-0.2.0-01` |
| Moko MVVM flow | `dev.icerock.moko:mvvm-flow` | `0.16.1-0.2.0-01` |
| Molecule runtime | `app.cash.molecule:molecule-runtime` | `2.2.0-0.2.0` |

## Storage

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| SQLDelight runtime | `app.cash.sqldelight:runtime` | `2.2.1-0.2.0` |
| SQLDelight coroutines extensions | `app.cash.sqldelight:coroutines-extensions` | `2.2.1-0.2.0` |
| SQLDelight native driver | `app.cash.sqldelight:native-driver` | `2.2.1-0.2.0` |
| Multiplatform Settings | `com.russhwolf:multiplatform-settings` | `1.4.0-SNAPSHOT-0.2.0` |
| Multiplatform Settings coroutines | `com.russhwolf:multiplatform-settings-coroutines` | `1.4.0-SNAPSHOT-0.2.0` |
| Multiplatform Settings serialization | `com.russhwolf:multiplatform-settings-serialization` | `1.4.0-SNAPSHOT-0.2.0` |
| AndroidX DataStore | `androidx.datastore:*` | `1.3.0-alpha05-0.2.0` |
| AndroidX SQLite | `androidx.sqlite:*` | `2.7.0-alpha01-0.2.0` |
| AndroidX Room | `androidx.room:*` | `3.0.0-alpha01-0.2.0` |

## DI And Architecture

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Koin core | `io.insert-koin:koin-core` | `4.1.1-0.2.0-01` |
| Koin annotations | `io.insert-koin:koin-annotations` | `2.3.1-0.2.0` |
| Koin KSP compiler | `io.insert-koin:koin-ksp-compiler` | `2.3.1-0.2.0` |
| Kodein DI | `org.kodein.di:kodein-di` | `7.31.0-0.2.0` |
| FlowRedux | `com.freeletics.flowredux2:flowredux` | `2.0-SNAPSHOT-0.2.0-01` |
| Khonshu state machine | `com.freeletics.khonshu:state-machine` | `0.34.4-0.2.0-02` |
| Workflow runtime | `com.squareup.workflow1:workflow-runtime` | `1.24.04-0.2.0` |
| Arrow core | `io.arrow-kt:arrow-core` | `2.2.0-SNAPSHOT-0.2.0` |
| Arrow fx coroutines | `io.arrow-kt:arrow-fx-coroutines` | `2.2.0-SNAPSHOT-0.2.0` |

## Crypto And Utilities

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| KotlinCrypto SHA1 | `org.kotlincrypto.hash:sha1` | `0.8.0-0.2.0` |
| Kotlinx crypto AES | `io.github.andreypfau:kotlinx-crypto-aes` | `0.0.5-0.2.0-03` |
| Kotlinx crypto SHA2 | `io.github.andreypfau:kotlinx-crypto-sha2` | `0.0.5-0.2.0-03` |
| Kotlinx crypto HMAC | `io.github.andreypfau:kotlinx-crypto-hmac` | `0.0.5-0.2.0-03` |
| WhatIf | `com.github.skydoves:whatif` | `1.2.2-0.2.0-01` |
| Kermit logging | `co.touchlab:kermit` | `2.0.8-0.2.0` |
| Kermit OHOS artifact | `co.touchlab:kermit-ohosarm64` | `2.0.8-0.2.0` |
| Paging common | `app.cash.paging:paging-common` | `3.3.0-alpha02-0.5.1-0.2.0` |

## Testing

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Turbine | `app.cash.turbine:turbine` | `1.2.1-0.2.0` |
