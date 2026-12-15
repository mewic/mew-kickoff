# End every run with an actionable summary

Use this on every exit: delivered, verified but not yet delivered, blocked, incomplete/failed, deferred, cancelled, budget stop, missing approval or unavailable environment. These are report labels, not new approval states. Never advance plan state to match a desired label. A verified result is delivered only through the existing approval transition. For an interrupted run, produce the summary as soon as the session can resume safely; do not imply a crash produced a report.

Lead with the achieved user outcome or the concrete blocker. Name the final artifact/revision, evidence and next action. Keep the user-facing summary concise; the full evidence stays project-local. Write the summary in the selected plan's **Non-authoritative observations**, after `<!-- mew-pro-records -->`, or return it in chat if no valid writable plan exists. This avoids adding an unregistered file to a gated run directory or invalidating evidence after verification. Do not rewrite decision-bearing content or fabricate a ledger for a run that never started. Do not use this summary to authorize changed scope.

```text
Status: <label and reason>; plan/revision/run: <identity or unknown>
Outcome: <what is usable, artifact/revision, and what remains unavailable>
Completion: tasks <passed>/<total>; mandatory criteria <passed>/<total>
Evidence: <project-relative reports, commands/exit codes or observed checks, candidate fingerprint>
Open findings/limits: <criterion, concrete issue, impact; or none supported by evidence>
Elapsed: <observed wall time and measurement window, or unknown>
Work: agents <observed starts, or unknown>; fix rounds <actual, or unknown>;
      critique rounds <actual, including unsuccessful>; rework <what changed and why>
Routing: <host/role; requested model/effort; observed model/effort or unknown>
Usage: input <value or unknown>; cache writes <value or unknown>;
       cache reads <value or unknown>; output <value or unknown>;
       <source, unit and coverage: parent/children, partial/full>
Next action: <specific action, owner and required decision/access/check; or none>
```

Count tasks from the selected plan, not dispatch attempts. A task passes only when its mandatory outcomes and required review pass on the final candidate. Count mandatory criteria once from the binding agreement, preserving failed, unstarted and unavailable items in the denominator. Superseded evidence is not a pass. If no authoritative total exists, use `unknown`, never `0/0` to imply completion. When nothing started but a plan exists, report `0/<planned total>`. List omitted environments and their affected criteria explicitly.

Use measured elapsed time with start/end or timer provenance; disclose interrupted or partial timing. Count actual agent starts separately from dispatch reservations; count retries as additional starts and failed fix/critique rounds as work. Use `0` only when observed, otherwise `unknown`. Record requested and observed model/effort separately for each route, including retries/review; hidden runtime identity stays unknown. Do not infer observation from configuration.

Use exposed usage with its exact category definitions. Do not convert an aggregate into invented input, cache writes, cache reads or output. Mark missing categories unknown, retain partial coverage and avoid double counting parent-inclusive child totals. Do not infer price or savings from raw token totals. Comparisons need equivalent inputs, measured accepted outcomes and failures retained in the denominator; no unsupported efficiency claim.

For blocked/incomplete runs, name the first unresolved mandatory criterion and the smallest authorized recovery step. For deferred/cancelled work, state what was retained and how to resume with a compatible approved plan. For verified/delivered work, identify the actual usable artifact and any optional limits without concealing a mandatory gap. End-state reporting never turns an unverified criterion into success.
