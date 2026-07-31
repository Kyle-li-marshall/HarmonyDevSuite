## Logic Context

Goal: implement the Cangjie `ScoreFormatter.labelsAtLeast` stub from the Java
source behavior.

Target surface: `{{CJ_FILE}}`, function
`ScoreFormatter.labelsAtLeast(scores: ArrayList<?Int64>, minScore: Int64)`.
Replace only the body of that function.

Owner/source: Java method `ScoreFormatter.labelsAtLeast` in `{{JAVA_FILE}}`,
lines {{JAVA_RANGE_START}}-{{JAVA_RANGE_END}}. This Java method is the source of
truth for filtering, ordering, string label shape, and null handling.

Access path: Cangjie callers use the static `ScoreFormatter.labelsAtLeast`
function.

Rule assumptions:

| capability | status | gap |
| --- | --- | --- |
| Java `List<Integer>` iteration, null filtering, `ArrayList<String>` append, integer comparison, and string concatenation mapped to Cangjie using configured rule evidence. | coder must verify | Run `cangjie_context_query.py` with `java_file={{JAVA_FILE}}`, `java_range=[{{JAVA_RANGE_START}}, {{JAVA_RANGE_END}}]`, and one narrow `context7_query`; read the generated `rules_file` before editing. |

State/fallback/protection contract: there is no fallback owner. Do not add a
mock, helper class, helper function, new package, dependency, or alternate API.
Do not modify `UnsupportedException`, `main`, `cjpm.toml`, or Java source.

## Rule Query Targets

| capability | java_file | java_range | target_cj_file | target_symbol | classpath | context7_query | status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| list filter + label format | {{JAVA_FILE}} | {{JAVA_RANGE_START}}-{{JAVA_RANGE_END}} | {{CJ_FILE}} | ScoreFormatter.labelsAtLeast | (none) | ohos kit Cangjie ArrayList iterate filter and string format | coder must verify |

## Proven API Mapping

None pre-proven. The coder runs the narrow query above before editing.

## Owner And Source Facts

- Java `ScoreFormatter.labelsAtLeast` (`{{JAVA_FILE}}` lines
  {{JAVA_RANGE_START}}-{{JAVA_RANGE_END}}) owns the filter/order/label/null
  behavior.
- Cangjie consumers call the static `ScoreFormatter.labelsAtLeast` in
  `{{CJ_FILE}}`; the current stub body is `throw UnsupportedException()`, and a
  declaration comment sits above the Cangjie function.

## Coverage Ledger Skeleton

| scenario_id | source_anchor | target_anchor | expected_behavior | status |
| --- | --- | --- | --- | --- |
| labels-at-least | {{JAVA_FILE}}:{{JAVA_RANGE_START}}-{{JAVA_RANGE_END}} | {{CJ_FILE}}::ScoreFormatter.labelsAtLeast | iterate scores in input order; skip null entries; include values greater than or equal to `minScore`; return labels formatted exactly as `score-<value>`; preserve the declaration comment | pending |

## Forbidden

- Do not edit files outside `{{CJ_FILE}}`.
- Do not alter function signature, imports, class declarations, `main`, or
  `UnsupportedException`.
- Do not return placeholder data.
- Do not delete null handling.
- Do not change the label format or drop the declaration comment.
- Do not add mocks, helper declarations, or dependency mappings.

## Advisory Gaps

None initially. If the rule query fails because Context7 is not configured,
Context7 cannot return usable evidence, or an explicitly selected local x2cj
provider cannot run, block the edit and write `issues.md` instead of
implementing from memory.
