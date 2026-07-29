# HarmonyOS KMP Foundation Libraries

Snapshot: 2026-06-27.

Primary source: CPF-KMP-CMP docs, `zh-cn/深入开发/三方库.md`.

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
- Before replacing a source dependency with a stub, fixture, or in-memory implementation, check this file for an adapted library. If a listed library covers the capability, use it or record a concrete build/API blocker.
- Dependency resolution must produce a capability-level plan for Android-only libraries such as Hilt, Room, DataStore, Retrofit/OkHttp, Coil/Glide/Picasso, WorkManager/background work, logging, crypto, paging, protobuf, and tests.
- Prefer production-capable KMP libraries over manual service locators or in-memory repositories when the source behavior requires persistence, networking, DI, image loading, or stream testing.

## Target Variant Support Audit

Generated from Gradle module metadata in `maven-public` / `maven-hw` on 2026-06-27. `yes` means the published Gradle metadata contains that target variant. `no` means the artifact exists but that target variant was not found. `unknown` means metadata was missing or only a POM was visible.

Dependency resolver rules:

- Evaluate compatibility against the required target matrix, not every declared target in the template.
- `ohosArm64=yes` is enough for the default benchmark target because `ohosArm64` is required and `ohosX64` is optional unless requested.
- If `ohosX64=no`, do not force simulator/x64 builds or let template `ohosX64()` declarations fail the migration unless the user explicitly requested x64 support.
- If x64 support is requested, every HarmonyOS-reachable dependency must have `ohosX64=yes` or a documented blocker/adapter.
- When SQLDelight native driver is selected for `ohosArm64`, read its indexed cookbook and apply
  the required consumer linker configuration. Do not infer that `-lsqlite3` means the adapted
  SQLiter KLIB is missing SQLite, and do not create a dummy archive or manual library search path.

| Capability | Gradle coordinate | Version | ohosArm64 | ohosX64 | Metadata source |
|---|---|---:|:---:|:---:|---|
| Compose export | `org.jetbrains.compose.export:export` | `1.9.2` | unknown | unknown | missing |
| Coroutines | `org.jetbrains.kotlinx:kotlinx-coroutines-core` | `1.10.2-0.3.0` | yes | yes | maven-public |
| Coroutines test | `org.jetbrains.kotlinx:kotlinx-coroutines-test` | `1.10.2-0.3.0` | yes | yes | maven-public |
| AtomicFu | `org.jetbrains.kotlinx:atomicfu` | `0.31.0-0.3.0` | yes | yes | maven-public |
| Date/time | `org.jetbrains.kotlinx:kotlinx-datetime` | `0.7.1-0.3.0` | yes | yes | maven-public |
| Immutable collections | `org.jetbrains.kotlinx:kotlinx-collections-immutable` | `0.4-0.3.0` | yes | no | maven-public |
| Kotlinx IO core | `org.jetbrains.kotlinx:kotlinx-io-core` | `0.9.0-0.3.0` | yes | yes | maven-public |
| Kotlinx IO bytestring | `org.jetbrains.kotlinx:kotlinx-io-bytestring` | `0.9.0-0.3.0` | yes | yes | maven-public |
| UUID | `com.benasher44:uuid` | `0.8.4-0.3.0` | yes | no | maven-public |
| Okio | `com.squareup.okio:okio` | `3.16.4-0.3.0` | yes | yes | maven-public |
| Serialization core | `org.jetbrains.kotlinx:kotlinx-serialization-core` | `1.9.1-0.3.0` | yes | yes | maven-public |
| Serialization JSON | `org.jetbrains.kotlinx:kotlinx-serialization-json` | `1.9.1-0.3.0` | yes | yes | maven-public |
| Serialization JSON IO | `org.jetbrains.kotlinx:kotlinx-serialization-json-io` | `1.9.1-0.3.0` | yes | yes | maven-public |
| Serialization Protobuf | `org.jetbrains.kotlinx:kotlinx-serialization-protobuf` | `1.9.1-0.3.0` | yes | yes | maven-public |
| Wire runtime | `com.squareup.wire:wire-runtime` | `6.0.0-alpha03-0.3.0` | yes | no | maven-public |
| Pbandk runtime | `pro.streem.pbandk:pbandk-runtime` | `0.16.0-0.3.0` | yes | no | maven-public |
| Ktor client core | `io.ktor:ktor-client-core` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor client CIO | `io.ktor:ktor-client-cio` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor client logging | `io.ktor:ktor-client-logging` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor content negotiation | `io.ktor:ktor-client-content-negotiation` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor client JSON | `io.ktor:ktor-client-json` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor serialization | `io.ktor:ktor-serialization` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor serialization kotlinx | `io.ktor:ktor-serialization-kotlinx` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor serialization JSON | `io.ktor:ktor-serialization-kotlinx-json` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor HTTP | `io.ktor:ktor-http` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor IO | `io.ktor:ktor-io` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor utils | `io.ktor:ktor-utils` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor SSE | `io.ktor:ktor-sse` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor websockets | `io.ktor:ktor-client-websockets` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor websocket serialization | `io.ktor:ktor-websocket-serialization` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor events | `io.ktor:ktor-events` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor server core | `io.ktor:ktor-server-core` | `3.3.3-0.3.0` | yes | no | maven-public |
| Ktor server CIO | `io.ktor:ktor-server-cio` | `3.3.3-0.3.0` | yes | no | maven-public |
| Coil image loading | `io.coil-kt.coil3:coil` | `3.3.0-0.3.0` | yes | no | maven-public |
| Coil Compose | `io.coil-kt.coil3:coil-compose` | `3.3.0-0.3.0` | yes | no | maven-public |
| Coil Ktor networking | `io.coil-kt.coil3:coil-network-ktor3` | `3.3.0-0.3.0` | yes | no | maven-public |
| Coil GIF | `io.coil-kt.coil3:coil-gif` | `3.3.0-0.3.0` | yes | no | maven-public |
| Lottie animation | `io.github.alexzhirkevich:compottie` | `2.0.2-0.3.0` | yes | no | maven-public |
| Lottie network | `io.github.alexzhirkevich:compottie-network` | `2.0.2-0.3.0` | yes | no | maven-public |
| Lottie resources | `io.github.alexzhirkevich:compottie-resources` | `2.0.2-0.3.0` | yes | no | maven-public |
| Blur effects | `dev.chrisbanes.haze:haze` | `1.7.2-0.3.0` | yes | no | maven-public |
| Moko resources | `dev.icerock.moko:resources` | `0.26.0-0.3.0` | yes | yes | maven-public |
| Moko resources compose | `dev.icerock.moko:resources-compose` | `0.26.0-0.3.0` | yes | yes | maven-public |
| Moko MVVM core | `dev.icerock.moko:mvvm-core` | `0.16.1-0.3.0` | yes | no | maven-public |
| Moko MVVM state | `dev.icerock.moko:mvvm-state` | `0.16.1-0.3.0` | yes | no | maven-public |
| Moko MVVM flow | `dev.icerock.moko:mvvm-flow` | `0.16.1-0.3.0` | yes | no | maven-public |
| Molecule runtime | `app.cash.molecule:molecule-runtime` | `2.2.0-0.3.0` | yes | no | maven-public |
| SQLDelight runtime | `app.cash.sqldelight:runtime` | `2.2.1-0.3.0` | yes | no | maven-public |
| SQLDelight coroutines extensions | `app.cash.sqldelight:coroutines-extensions` | `2.2.1-0.3.0` | yes | no | maven-public |
| SQLDelight native driver | `app.cash.sqldelight:native-driver` | `2.2.1-0.3.0` | yes | no | maven-public |
| SQLDelight SQLite driver | `app.cash.sqldelight:sqlite-driver` | `2.2.1-0.3.0` | no | no | maven-public |
| SQLiter driver | `co.touchlab:sqliter-driver` | `1.3.3-0.3.0` | yes | no | maven-public |
| Multiplatform Settings | `com.russhwolf:multiplatform-settings` | `1.3.0-0.3.0` | yes | no | maven-public |
| Multiplatform Settings coroutines | `com.russhwolf:multiplatform-settings-coroutines` | `1.3.0-0.3.0` | yes | no | maven-public |
| Multiplatform Settings serialization | `com.russhwolf:multiplatform-settings-serialization` | `1.3.0-0.3.0` | yes | no | maven-public |
| AndroidX SQLite bundled | `androidx.sqlite:sqlite-bundled` | `2.7.0-alpha01-0.3.0` | yes | no | maven-public |
| AndroidX SQLite framework | `androidx.sqlite:sqlite-framework` | `2.7.0-alpha01-0.3.0` | yes | no | maven-public |
| Koin core | `io.insert-koin:koin-core` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin compose | `io.insert-koin:koin-compose` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin compose viewmodel | `io.insert-koin:koin-compose-viewmodel` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin compose viewmodel navigation | `io.insert-koin:koin-compose-viewmodel-navigation` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin core annotations | `io.insert-koin:koin-core-annotations` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin core coroutines | `io.insert-koin:koin-core-coroutines` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin core viewmodel | `io.insert-koin:koin-core-viewmodel` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin Ktor | `io.insert-koin:koin-ktor` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin test | `io.insert-koin:koin-test` | `4.1.1-0.3.0` | yes | no | maven-public |
| Koin annotations | `io.insert-koin:koin-annotations` | `2.3.1-0.3.0` | yes | no | maven-public |
| Koin KSP compiler | `io.insert-koin:koin-ksp-compiler` | `2.3.1-0.3.0` | no | no | maven-public |
| Kodein DI | `org.kodein.di:kodein-di` | `7.31.0-0.3.0` | yes | no | maven-public |
| Kodein DI conf | `org.kodein.di:kodein-di-conf` | `7.31.0-0.3.0` | yes | no | maven-public |
| Kodein DI Compose | `org.kodein.di:kodein-di-framework-compose` | `7.31.0-0.3.0` | yes | no | maven-public |
| FlowRedux | `com.freeletics.flowredux2:flowredux` | `2.0.0-0.3.0` | yes | no | maven-public |
| Khonshu state machine | `com.freeletics.khonshu:state-machine` | `0.34.4-0.3.0` | yes | no | maven-public |
| Workflow runtime | `com.squareup.workflow1:workflow-runtime` | `1.24.04-0.3.0` | yes | no | maven-public |
| Arrow core | `io.arrow-kt:arrow-core` | `2.2.0-SNAPSHOT-0.3.0` | yes | no | maven-public |
| Arrow fx coroutines | `io.arrow-kt:arrow-fx-coroutines` | `2.2.0-SNAPSHOT-0.3.0` | yes | no | maven-public |
| Kotlinx crypto AES | `io.github.andreypfau:kotlinx-crypto-aes` | `0.0.5-0.3.0` | yes | no | maven-public |
| Kotlinx crypto SHA2 | `io.github.andreypfau:kotlinx-crypto-sha2` | `0.0.5-0.3.0` | yes | no | maven-public |
| Kotlinx crypto HMAC | `io.github.andreypfau:kotlinx-crypto-hmac` | `0.0.5-0.3.0` | yes | no | maven-public |
| WhatIf | `com.github.skydoves:whatif` | `1.2.2-0.3.0` | yes | no | maven-public |
| Kermit logging | `co.touchlab:kermit` | `2.0.8-0.3.0` | yes | no | maven-public |
| Kermit OHOS artifact | `co.touchlab:kermit-ohosarm64` | `2.0.8-0.3.0` | yes | no | maven-public |
| Paging common | `app.cash.paging:paging-common` | `3.3.0-alpha02-0.5.1-0.3.0` | yes | no | maven-public |
| Turbine | `app.cash.turbine:turbine` | `1.2.1-0.3.0` | yes | no | maven-public |

## Core

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Kotlin | `org.jetbrains.kotlin.multiplatform` / Kotlin plugins | `2.2.21` CPF-KMP-CMP baseline |
| Compose Multiplatform | `org.jetbrains.compose` | `1.9.2` CPF-KMP-CMP baseline |
| Compose export | `org.jetbrains.compose.export:export` | `1.9.2` CPF-KMP-CMP baseline |
| Coroutines | `org.jetbrains.kotlinx:kotlinx-coroutines-core` | `1.10.2-0.3.0` |
| Coroutines test | `org.jetbrains.kotlinx:kotlinx-coroutines-test` | `1.10.2-0.3.0` |
| AtomicFu | `org.jetbrains.kotlinx:atomicfu` | `0.31.0-0.3.0` |
| Date/time | `org.jetbrains.kotlinx:kotlinx-datetime` | `0.7.1-0.3.0` |
| Immutable collections | `org.jetbrains.kotlinx:kotlinx-collections-immutable` | `0.4-0.3.0` |
| Kotlinx IO core | `org.jetbrains.kotlinx:kotlinx-io-core` | `0.9.0-0.3.0` |
| Kotlinx IO bytestring | `org.jetbrains.kotlinx:kotlinx-io-bytestring` | `0.9.0-0.3.0` |
| UUID | `com.benasher44:uuid` | `0.8.4-0.3.0` |
| Okio | `com.squareup.okio:okio` | `3.16.4-0.3.0` |

## Serialization

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Serialization core | `org.jetbrains.kotlinx:kotlinx-serialization-core` | `1.9.1-0.3.0` |
| Serialization JSON | `org.jetbrains.kotlinx:kotlinx-serialization-json` | `1.9.1-0.3.0` |
| Serialization JSON IO | `org.jetbrains.kotlinx:kotlinx-serialization-json-io` | `1.9.1-0.3.0` |
| Serialization Protobuf | `org.jetbrains.kotlinx:kotlinx-serialization-protobuf` | `1.9.1-0.3.0` |
| Wire runtime | `com.squareup.wire:wire-runtime` | `6.0.0-alpha03-0.3.0` |
| Pbandk runtime | `pro.streem.pbandk:pbandk-runtime` | `0.16.0-0.3.0` |

## Network

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Retrofit/OkHttp replacement | Ktor client stack below | Prefer for shared API clients |
| Ktor client core | `io.ktor:ktor-client-core` | `3.3.3-0.3.0` |
| Ktor client CIO | `io.ktor:ktor-client-cio` | `3.3.3-0.3.0` |
| Ktor client logging | `io.ktor:ktor-client-logging` | `3.3.3-0.3.0` |
| Ktor content negotiation | `io.ktor:ktor-client-content-negotiation` | `3.3.3-0.3.0` |
| Ktor client JSON | `io.ktor:ktor-client-json` | `3.3.3-0.3.0` |
| Ktor serialization | `io.ktor:ktor-serialization` | `3.3.3-0.3.0` |
| Ktor serialization kotlinx | `io.ktor:ktor-serialization-kotlinx` | `3.3.3-0.3.0` |
| Ktor serialization JSON | `io.ktor:ktor-serialization-kotlinx-json` | `3.3.3-0.3.0` |
| Ktor HTTP | `io.ktor:ktor-http` | `3.3.3-0.3.0` |
| Ktor IO | `io.ktor:ktor-io` | `3.3.3-0.3.0` |
| Ktor utils | `io.ktor:ktor-utils` | `3.3.3-0.3.0` |
| Ktor SSE | `io.ktor:ktor-sse` | `3.3.3-0.3.0` |
| Ktor websockets | `io.ktor:ktor-client-websockets` | `3.3.3-0.3.0` |
| Ktor websocket serialization | `io.ktor:ktor-websocket-serialization` | `3.3.3-0.3.0` |
| Ktor events | `io.ktor:ktor-events` | `3.3.3-0.3.0` |
| Ktor server core | `io.ktor:ktor-server-core` | `3.3.3-0.3.0` |
| Ktor server CIO | `io.ktor:ktor-server-cio` | `3.3.3-0.3.0` |

## UI And Resources

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Coil/Glide/Picasso replacement | Coil3 stack below | Prefer for shared image loading |
| Coil image loading | `io.coil-kt.coil3:coil` | `3.3.0-0.3.0` |
| Coil Compose | `io.coil-kt.coil3:coil-compose` | `3.3.0-0.3.0` |
| Coil Ktor networking | `io.coil-kt.coil3:coil-network-ktor3` | `3.3.0-0.3.0` |
| Coil GIF | `io.coil-kt.coil3:coil-gif` | `3.3.0-0.3.0` |
| Lottie animation | `io.github.alexzhirkevich:compottie` | `2.0.2-0.3.0` |
| Lottie network | `io.github.alexzhirkevich:compottie-network` | `2.0.2-0.3.0` |
| Lottie resources | `io.github.alexzhirkevich:compottie-resources` | `2.0.2-0.3.0` |
| Blur effects | `dev.chrisbanes.haze:haze` | `1.7.2-0.3.0` |
| Moko resources | `dev.icerock.moko:resources` | `0.26.0-0.3.0` |
| Moko resources compose | `dev.icerock.moko:resources-compose` | `0.26.0-0.3.0` |
| Moko MVVM core | `dev.icerock.moko:mvvm-core` | `0.16.1-0.3.0` |
| Moko MVVM state | `dev.icerock.moko:mvvm-state` | `0.16.1-0.3.0` |
| Moko MVVM flow | `dev.icerock.moko:mvvm-flow` | `0.16.1-0.3.0` |
| Molecule runtime | `app.cash.molecule:molecule-runtime` | `2.2.0-0.3.0` |

## Storage

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Room/SQLite replacement option | AndroidX Room3/SQLite or SQLDelight below | Do not default to in-memory when source persistence is in scope |
| SQLDelight runtime | `app.cash.sqldelight:runtime` | `2.2.1-0.3.0` |
| SQLDelight coroutines extensions | `app.cash.sqldelight:coroutines-extensions` | `2.2.1-0.3.0` |
| SQLDelight native driver | `app.cash.sqldelight:native-driver` | `2.2.1-0.3.0` |
| SQLDelight SQLite driver | `app.cash.sqldelight:sqlite-driver` | `2.2.1-0.3.0` |
| SQLiter driver | `co.touchlab:sqliter-driver` | `1.3.3-0.3.0` |
| Multiplatform Settings | `com.russhwolf:multiplatform-settings` | `1.3.0-0.3.0` |
| Multiplatform Settings coroutines | `com.russhwolf:multiplatform-settings-coroutines` | `1.3.0-0.3.0` |
| Multiplatform Settings serialization | `com.russhwolf:multiplatform-settings-serialization` | `1.3.0-0.3.0` |
| AndroidX DataStore | `androidx.datastore:*` | `1.3.0-alpha05-0.3.0` |
| AndroidX Room3 | `androidx.room3:*` | `3.0.0-alpha01-0.3.0` |
| AndroidX SQLite | `androidx.sqlite:*` | `2.7.0-alpha01-0.3.0` |
| AndroidX SQLite bundled | `androidx.sqlite:sqlite-bundled` | `2.7.0-alpha01-0.3.0` |
| AndroidX SQLite framework | `androidx.sqlite:sqlite-framework` | `2.7.0-alpha01-0.3.0` |

## DI And Architecture

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Hilt/Dagger replacement | Koin/Kodein stack below | Prefer before manual service locator for non-trivial graphs |
| Koin core | `io.insert-koin:koin-core` | `4.1.1-0.3.0` |
| Koin compose | `io.insert-koin:koin-compose` | `4.1.1-0.3.0` |
| Koin compose viewmodel | `io.insert-koin:koin-compose-viewmodel` | `4.1.1-0.3.0` |
| Koin compose viewmodel navigation | `io.insert-koin:koin-compose-viewmodel-navigation` | `4.1.1-0.3.0` |
| Koin core annotations | `io.insert-koin:koin-core-annotations` | `4.1.1-0.3.0` |
| Koin core coroutines | `io.insert-koin:koin-core-coroutines` | `4.1.1-0.3.0` |
| Koin core viewmodel | `io.insert-koin:koin-core-viewmodel` | `4.1.1-0.3.0` |
| Koin Ktor | `io.insert-koin:koin-ktor` | `4.1.1-0.3.0` |
| Koin test | `io.insert-koin:koin-test` | `4.1.1-0.3.0` |
| Koin annotations | `io.insert-koin:koin-annotations` | `2.3.1-0.3.0` |
| Koin KSP compiler | `io.insert-koin:koin-ksp-compiler` | `2.3.1-0.3.0` |
| Kodein DI | `org.kodein.di:kodein-di` | `7.31.0-0.3.0` |
| Kodein DI conf | `org.kodein.di:kodein-di-conf` | `7.31.0-0.3.0` |
| Kodein DI Compose | `org.kodein.di:kodein-di-framework-compose` | `7.31.0-0.3.0` |
| FlowRedux | `com.freeletics.flowredux2:flowredux` | `2.0.0-0.3.0` |
| Khonshu state machine | `com.freeletics.khonshu:state-machine` | `0.34.4-0.3.0` |
| Workflow runtime | `com.squareup.workflow1:workflow-runtime` | `1.24.04-0.3.0` |
| Arrow core | `io.arrow-kt:arrow-core` | `2.2.0-SNAPSHOT-0.3.0` |
| Arrow fx coroutines | `io.arrow-kt:arrow-fx-coroutines` | `2.2.0-SNAPSHOT-0.3.0` |

## Crypto And Utilities

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| KotlinCrypto hash | `org.kotlincrypto.hash:*` | `0.8.0-0.3.0` |
| Kotlinx crypto AES | `io.github.andreypfau:kotlinx-crypto-aes` | `0.0.5-0.3.0` |
| Kotlinx crypto SHA2 | `io.github.andreypfau:kotlinx-crypto-sha2` | `0.0.5-0.3.0` |
| Kotlinx crypto HMAC | `io.github.andreypfau:kotlinx-crypto-hmac` | `0.0.5-0.3.0` |
| WhatIf | `com.github.skydoves:whatif` | `1.2.2-0.3.0` |
| Kermit logging | `co.touchlab:kermit` | `2.0.8-0.3.0` |
| Kermit OHOS artifact | `co.touchlab:kermit-ohosarm64` | `2.0.8-0.3.0` |
| Paging common | `app.cash.paging:paging-common` | `3.3.0-alpha02-0.5.1-0.3.0` |

## Testing

| Capability | Gradle coordinate | HarmonyOS version |
|---|---|---:|
| Turbine | `app.cash.turbine:turbine` | `1.2.1-0.3.0` |
