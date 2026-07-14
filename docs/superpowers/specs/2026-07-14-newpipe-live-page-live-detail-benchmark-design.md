# NewPipe Live Page and Live-Detail Benchmark Design

## Goal

Add one Android-to-KMP benchmark contract for the NewPipe app's Live kiosk and the complete live-detail experience reached by selecting a live entry. This work creates the benchmark scenario only. It does not implement a KMP conversion or provide a KMP reference repository.

The Android source at the pinned revision is the behavioral and visual source of truth. A converted result must preserve the original screen structure and behavior within the declared scope rather than reinterpret the product from fixtures or a replacement design.

## Identity and Reproducibility

- Case id: `newpipe-live-list-live-detail`
- Layer: `L3_MULTI_MODULE`
- Source repository: `https://github.com/TeamNewPipe/NewPipe.git`
- Source branch: `dev`
- Source commit: `3155aab7eae3168978013d6991746d8b1982117e`
- Source pin policy: `pinned_commit`
- Reference repository: absent (`reference: null`)
- Required target: `ohosArm64`

The pinned source commit owns all product semantics for the case. Live network content is not itself a stable oracle, so evaluation must use deterministic responses that exercise the original code's observable states while retaining the original data model, navigation identity, and page behavior.

## Scope

The project slice begins at NewPipe's Live kiosk list and includes the complete live-detail experience reached from any selected live item.

### Live list

The benchmark includes:

- `KioskFragment` behavior for the `live` kiosk;
- the original list/grid presentation and stream item fields;
- initial loading, populated, no-live-streams empty state, failure, and retry;
- pull-to-refresh or equivalent refresh behavior exposed by the pinned source;
- pagination and append failure/retry where the source service provides another page;
- selecting any live-stream item with its correct service id, URL, title, and stream identity.

“Every video” means every item returned by the Live list must use the same functional navigation and detail pipeline. The benchmark does not freeze one transient production response into a fixed set of independently implemented screens.

### Full live detail, excluding playback

After selecting a Live item, the benchmark includes the original `VideoDetailFragment` live-stream presentation and its source-backed sections:

- player/header region as a visual and interaction boundary;
- title, live status/duration treatment, metadata, description, and actions that belong to the detail presentation;
- channel identity and channel information shown on the detail page, including correct channel navigation boundary;
- comments list, comment metadata, loading, populated, disabled/unavailable, empty, error, pagination, and retry states supported by the source;
- related-video list, item metadata, loading, populated, empty/unavailable, error, pagination where supported, and retry;
- state restoration and section visibility rules observable in the pinned source.

The case explicitly excludes Media3/ExoPlayer integration, media-source resolution, playback services, background or popup playback, live-edge synchronization, stream protocol handling, and actual audio/video rendering. The player region must remain visually faithful and expose the original click boundary, but crossing that boundary may end the assessed flow.

Authentication, subscriptions, downloads, history persistence, settings outside this slice, complete channel pages, and navigation from a related-video item into another detail page are also out of scope. Channel information embedded in the live-detail page is in scope; opening the full channel page is a navigation-boundary assertion only.

## Source Boundaries

The benchmark contract should name at least these source entry points:

- `app/src/main/java/org/schabi/newpipe/fragments/list/kiosk/KioskFragment.java`
- `app/src/main/res/layout/fragment_kiosk.xml`
- `app/src/main/java/org/schabi/newpipe/fragments/detail/VideoDetailFragment.java`
- `app/src/main/res/layout/fragment_video_detail.xml`
- `app/src/main/res/layout-large-land/fragment_video_detail.xml`
- `app/src/main/java/org/schabi/newpipe/fragments/list/comments/CommentsFragment.java`
- `app/src/main/res/layout/fragment_comments.xml`
- `app/src/main/java/org/schabi/newpipe/fragments/list/videos/RelatedItemsFragment.java`
- `app/src/main/java/org/schabi/newpipe/info_list/InfoListAdapter.java`
- `app/src/main/java/org/schabi/newpipe/info_list/holder/CommentInfoItemHolder.java`
- `app/src/main/java/org/schabi/newpipe/util/NavigationHelper.java`

The broader reference paths should cover the kiosk, detail, comments, related-items, info-list holders, navigation, and the resources used by those units. Player and playback packages are excluded except where the detail page depends on a narrow interface needed to preserve the player-region boundary.

## Contract and Pipeline Integration

Add the YAML case under `Platform/backend/benchmarks/kmp-migration-bench/benchmarks/` and register it in `suite.yaml`. Reuse the existing full-migration benchmark scenario and its prepare, scope-binding, conversion, normalization, and scoring nodes; no new scenario DAG nodes are required.

The benchmark schema currently requires a repository-shaped `reference`. Extend it to accept either a repository object or `null`, while keeping the `reference` field itself required so that “no reference exists” is explicit rather than an accidental omission. Workspace preparation and scoring must treat a null reference as a supported mode:

- do not clone or resolve a reference repository;
- do not require `reference_commit.txt` when no reference exists;
- skip reference-alignment evidence and scoring rather than treating it as failure;
- score parity against the pinned Android source contract, deterministic behavioral evidence, and the produced KMP artifact;
- preserve existing behavior for all benchmark cases that declare a reference repository.

The case should assign zero weight to `reference_alignment` if that scoring dimension is present. All declared weights must still total 100.

## Evaluation and Hard Gates

Evaluation should emphasize UI parity, state/logic parity, navigation correctness, target readiness, and correct shared-code placement. Evidence must include:

- source-to-target mappings for the Live kiosk, stream rows, detail shell, channel block, comments, related items, and navigation;
- deterministic UI evidence for Live loading/populated/empty/error/retry and pagination states;
- deterministic detail evidence for metadata, channel information, comments, related videos, and their supported state variants;
- tests proving any Live item passes the correct stream identity into detail;
- evidence that no static list or hard-coded detail replaces source-backed behavior;
- evidence that the player boundary is present without claiming real playback support.

Required hard gates should include:

- pinned source commit verified;
- null reference accepted without clone or scoring failure;
- slicing plan exists before conversion;
- required target compiles;
- migrated UI and shareable state/logic live in `commonMain`;
- Live list states and pagination behavior pass deterministic tests;
- selected Live items pass correct service id and stream identity to the live-detail page;
- channel, comments, and related-video sections preserve original visibility and state behavior;
- no static content replaces extractor/repository behavior;
- no claim of actual playback is required for a passing score.

## Failure Handling

Extractor and network failures must be represented as user-visible states matching the pinned source. One section failing must follow the original detail-page behavior and must not be silently replaced with empty content. Tests should distinguish initial-page failure from append failure and distinguish comments unavailable/disabled from a true empty result where the source makes that distinction.

A missing reference is intentional configuration, not an external blocker. Conversely, a non-null malformed reference remains a contract error.

## Verification

Automated coverage should verify:

1. The schema accepts `reference: null` and continues to validate repository references.
2. Workspace preparation does not clone a reference for this case.
3. Scoring completes without reference artifacts and does not award or deduct reference-alignment points.
4. The new case is registered in suite execution order and exposed by the benchmark selector.
5. The source revision is immutable and the weights total 100.
6. Scope assertions mention the Live list, live-entry-to-live-detail navigation, live-detail metadata, channel information, comments, related videos, deterministic states, and the playback exclusion.
7. Existing benchmark contract, preparation, scoring, scenario, and frontend selector tests remain green.

## Deliverables

Implementation is limited to:

- the new benchmark YAML;
- suite and benchmark documentation registration;
- schema and pipeline support for an explicit null reference;
- backend regression tests for the contract and null-reference flow;
- frontend selector regression coverage if the selector uses a pinned case list.

No KMP source implementation, generated target project, reference repository, player integration, or product UI redesign is part of this change.
