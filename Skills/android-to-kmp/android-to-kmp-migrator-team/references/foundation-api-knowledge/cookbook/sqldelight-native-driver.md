# SQLDelight Native Driver Cookbook

Track: CPF-KMP-CMP 0.3.0.

Use for replacing Room/SQLite persistence when SQLDelight is selected.

## Coordinates

- `app.cash.sqldelight:runtime:2.2.1-0.3.0`
- `app.cash.sqldelight:coroutines-extensions:2.2.1-0.3.0`
- `app.cash.sqldelight:native-driver:2.2.1-0.3.0`

## Confirmed Packages And APIs

Evidence source: `foundation_api_evidence.json`.

- `app.cash.sqldelight.driver.native.NativeSqliteDriver`
- `app.cash.sqldelight.driver.native.*`

## Recommended Imports

```kotlin
import app.cash.sqldelight.db.SqlDriver
import app.cash.sqldelight.driver.native.NativeSqliteDriver
```

## Preferred Pattern

Keep driver creation behind expect/actual or a platform factory.

```kotlin
interface DatabaseDriverFactory {
    fun createDriver(): SqlDriver
}
```

In native/Harmony-specific source sets, create a `NativeSqliteDriver` with a simple database file name and platform-provided writable base path when supported by the target API.

```kotlin
class OhosDatabaseDriverFactory(
    private val databaseName: String,
) : DatabaseDriverFactory {
    override fun createDriver(): SqlDriver {
        return NativeSqliteDriver(
            schema = AppDatabase.Schema,
            name = databaseName,
        )
    }
}
```

## Android Source Replacement

- Room DAO interfaces -> SQLDelight `.sq` queries plus generated database APIs.
- `Room.databaseBuilder(context, Db::class.java, "name")` -> platform-specific `SqlDriver` factory.
- `Flow` query observation -> SQLDelight coroutines extensions when selected.

## HarmonyOS Constraints

- `native-driver:2.2.1-0.3.0` has `ohosArm64`; current metadata does not show `ohosX64`.
- Do not pass a path containing `/` as the database `name`. Keep filename and writable directory/base path separate if the driver/config API supports it.
- Verify native SQLite linkage/package behavior for HarmonyOS. If sysroot SQLite symbols are missing, use a bundled SQLite strategy or record a blocker.

## Avoid

- Do not keep Room or Android `Context` database APIs in common/Harmony code.
- Do not silently replace persisted state with an in-memory map unless persistence is out of scope or blocked with evidence.
