# UI and Screenshot Determinism

Use this reference only when the active work packet names `ui-screenshot-determinism`.

## Deterministic evidence

- Fix clock, locale, timezone, random seeds and generated identifiers.
- Freeze or explicitly advance animation progress.
- Replace remote images and network data with deterministic test providers.
- Capture meaningful states such as loading, empty, error and success separately.
- Use UI semantics and callback assertions for behavior; reserve screenshots for visual properties
  that semantics cannot prove.
- Keep test-clock waits separate from real wall-clock or external-device waits.

This reference does not add pixel parity to the migration validator. Pixel comparison remains the
standalone visual aligner's responsibility. The validator may use deterministic UI runtime evidence
only for contract-required structure, state and interaction checks.

## Validation

Reject screenshot evidence that depends on current time, live services, uncontrolled animation or
remote assets. Record fixture provenance so deterministic traffic cannot appear as production
network evidence.

Source review informed by
[rcosteira79/android-skills android-testing](https://github.com/rcosteira79/android-skills/blob/main/plugins/android-skills/skills/android-testing/SKILL.md).
