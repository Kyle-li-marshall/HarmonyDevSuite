# Task Report Language Design

## Goal

Generate human-facing Markdown artifacts in the platform language selected when a task is created. Chinese tasks produce Chinese prose and English tasks produce English prose. Runtime logs are outside this localization change.

## Task language contract

`TaskRequest`, `CustomTaskRequest`, and `TaskExecution` carry `report_language`, normalized to `zh` or `en` and defaulting to `zh` for backward compatibility. The frontend sends its current Vue i18n locale from every task creation entry point. The value is persisted with the task, so later UI language changes do not change an existing task's report language.

## Agent-generated Markdown

`AgentRunner` receives the task report language when the pipeline creates it. Every generated execution prompt includes a report-language contract. The contract applies to natural-language prose in all user-facing Markdown artifacts, including specifications, node reports, migration reports, validation reports, and final reports. Filenames, paths, commands, source code, JSON keys, schema fields, identifiers, status enum values, and quoted source evidence remain unchanged.

## Platform-generated Markdown

Platform services that synthesize Markdown receive the task language where they run as part of a task. Their headings and explanatory prose use the task language; machine-readable companion artifacts remain language-neutral. This implementation starts with Markdown generators reachable from the migration pipeline and does not translate historical files.

## Logging

Log localization is unchanged. Tool rendering and platform progress logs do not switch to English when `report_language=en`.

## Compatibility and tests

Old persisted tasks without `report_language` load as Chinese. Tests cover request/model normalization, prompt contracts for both languages, pipeline propagation, and frontend request payload wiring.
