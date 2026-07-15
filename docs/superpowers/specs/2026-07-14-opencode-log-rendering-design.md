# OpenCode Log Rendering Design

## Goal

Make pipeline logs readable by rendering OpenCode `tool_use` events as concise tool summaries with bounded content previews, while suppressing internal initialization noise.

## Event rendering

Rendering remains in the backend so live output, persisted output, pagination, and skill detection all see one stable text format. A completed `tool_use` event reads its tool name from `part.tool`, status/input/output/metadata from `part.state`, and emits:

- A header containing the tool name and normalized status.
- Important inputs such as file path, command, search pattern, and skill name.
- A bounded output preview. Short output is preserved; long output keeps the first 30 and last 10 lines and reports omitted lines plus total line/byte counts.
- A failure marker and useful error/output text for failed tools.

Unknown tools use generic labeled input fields instead of falling back to raw event JSON. Sensitive values whose keys indicate tokens, passwords, secrets, API keys, authorization, or cookies are redacted.

## Noise filtering

OpenCode stderr remains available for warnings, errors, and meaningful progress. The renderer suppresses initialization-only messages (`loading` configuration candidates, `init`, disabled LSP/formatter notices), strips the embedded structured timestamp because the platform already adds its own timestamp, and preserves other relevant WARN/ERROR/session/subagent/tool/message lines.

## Compatibility

Existing `tool`, `tool_result`, text, error, and skill-marker behavior remains intact. The frontend terminal and paginated log API require no schema changes.

## Verification

Backend unit tests cover read content previews, long-output truncation, bash/search/write/skill inputs, failures, sensitive value redaction, noise suppression, timestamp cleanup, and preservation of meaningful warnings.
