# Failure Taxonomy

Use these IDs in every evaluation report.

## A. Analysis Failures

| ID | Failure |
|---|---|
| A1 | Missed screen, route, or entry point. |
| A2 | Missed resource, theme, image, string, dimension, or animation. |
| A3 | Missed data flow, state owner, repository, or observable stream. |
| A4 | Missed platform API or runtime capability. |
| A5 | Missed loading, empty, error, or edge state. |
| A6 | Scope boundaries incorrect or not source-backed. |

## B. Migration Defects

| ID | Failure |
|---|---|
| B1 | Platform API imported into production `commonMain`. |
| B2 | JVM-only or Android-only dependency kept in shared implementation. |
| B3 | Missing or incorrect `expect/actual` boundary. |
| B4 | UI structure, layout, or resource mapping not equivalent. |
| B5 | Navigation, state, or interaction behavior not equivalent. |
| B6 | Visible data parsed into state but not rendered. |
| B7 | Persistence semantics changed without accepted difference. |
| B8 | Network/API contract changed without accepted difference. |
| B9 | Fake data, placeholder, TODO, or empty implementation hides missing logic. |

## C. Build Defects

| ID | Failure |
|---|---|
| C1 | Gradle plugin or module configuration error. |
| C2 | Source set dependency or hierarchy error. |
| C3 | Version conflict or incompatible dependency. |
| C4 | KSP, Room, SQLDelight, serialization, or generated-code configuration error. |
| C5 | Missing runtime packaging or platform app entry point. |

## D. Validation Defects

| ID | Failure |
|---|---|
| D1 | Required target was not built or tested. |
| D2 | UI scope has no screenshot or visual evidence. |
| D3 | Tests cover the wrong scope or only generated placeholders. |
| D4 | Reference comparison not performed when a reference exists. |
| D5 | Logs or raw evidence missing from run artifacts. |

## E. Orchestration Defects

| ID | Failure |
|---|---|
| E1 | Large project not sliced before implementation. |
| E2 | Phase gate accepted incomplete or contradictory artifacts. |
| E3 | Validation started before `ready_for_validation: true`. |
| E4 | Remediation loop changed unrelated behavior. |

