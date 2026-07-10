# Ktor Client Cookbook

Track: CPF-KMP-CMP 0.3.0.

Use for replacing Retrofit/OkHttp-style API clients in shared KMP code when HarmonyOS is in scope.

## Coordinates

- `io.ktor:ktor-client-core:3.3.3-0.3.0`
- `io.ktor:ktor-client-content-negotiation:3.3.3-0.3.0`
- `io.ktor:ktor-serialization-kotlinx-json:3.3.3-0.3.0`
- Optional: `io.ktor:ktor-client-logging:3.3.3-0.3.0`

## Confirmed Packages And APIs

Evidence source: `foundation_api_evidence.json`.

- `io.ktor.client.HttpClient`
- `io.ktor.client.request.*`
- `io.ktor.client.statement.*`
- `io.ktor.client.call.*`
- `io.ktor.client.plugins.contentnegotiation.ContentNegotiation`
- `io.ktor.serialization.kotlinx.json.json`
- `kotlinx.serialization.json.Json`

## Recommended Imports

```kotlin
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.request.get
import io.ktor.client.request.parameter
import io.ktor.client.request.url
import io.ktor.http.ContentType
import io.ktor.http.contentType
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json
```

## Preferred Pattern

Create one small API client around an injected `HttpClient`; keep DTO mapping separate from UI state.

```kotlin
class NewsApi(
    private val client: HttpClient,
    private val baseUrl: String,
) {
    suspend fun topic(id: String): TopicDto =
        client.get {
            url("$baseUrl/topics/$id")
            contentType(ContentType.Application.Json)
        }.body()
}
```

Configure JSON in common code:

```kotlin
fun createJson() = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
}

fun createHttpClient() = HttpClient {
    install(ContentNegotiation) {
        json(createJson())
    }
}
```

## Android Source Replacement

- Retrofit interface method -> concrete suspend function on a Ktor-backed client.
- `@GET`, `@Query`, `@Path` annotations -> explicit `client.get { url(...); parameter(...) }`.
- OkHttp interceptor assumptions -> explicit Ktor plugin or wrapper; do not keep OkHttp reachable in common/Harmony code unless target support is proven.

## HarmonyOS Constraints

- `ohosArm64` is available for the listed 0.3.0 Ktor artifacts; `ohosX64` is not available in the current metadata.
- Do not make simulator/x64 a required gate unless the user explicitly asked for x64 support.
- Do not assume native HTTPS/TLS works from `HttpClient(CIO)` without target-specific runtime evidence. If HTTPS is required and engine behavior is unverified, use a platform actual or record a blocker.

## Avoid

- Do not keep Retrofit/OkHttp in `commonMain` or `ohosMain`.
- Do not return raw JSON strings as final logic when source has typed DTO behavior.
- Do not write placeholder API clients if Ktor is selected and compile evidence exists.
