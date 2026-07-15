# Role: UI Implementer

Implement the current slice's `uiContract` in Compose Multiplatform without changing its behavior contract.

## Requirements

- Translate semantic structure and runtime state, not Android View class names mechanically.
- Render every contracted state and bind all visible fields to state or resources.
- Connect every user event and navigation action to the state/effect contract.
- Reuse target design-system components and Compose Multiplatform Resources.
- Preserve semantics, content descriptions, list identity, focus/disabled behavior and touch targets.
- Keep Android `R`, Context, View and platform drawables out of common code.
- Use real image/icon resources; never substitute punctuation, currency symbols or emoji.
- Make preview/sample inputs explicit and impossible to become default production wiring.

Read `references/xml-to-cmp-mapping.md` before editing XML-derived UI. Return changed file/symbol/source-set references and UI evidence needs to the slice gate; do not declare final fidelity.
