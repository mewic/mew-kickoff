# Plan template instructions

Copy only the template below into the unused reserved plan path. Replace PLAN_ID with its filename stem and PLANNING_SESSION with the actual opaque planning session ID. Fill applicable fields; use explicit `none` with a reason where needed, not unresolved placeholders. The contract comment must be first, with exactly one records marker. Do not add keys to the contract. Draft lists must name every open decision and pending research dependency; clear items only after resolving them in the agreement. Quick can collapse the headings to short prose and one mapping row, but keeps the contract and all applicable facts, permissions and checks. No required model IDs, absolute paths or dependence on prior chat.

- List exact mutable files and any project files needed for candidate checks under `paths` at a Git worktree root. Include future additions. Only authorized files may be snapshotted. Keep Pro control storage out of this list.
- List every final deliverable requiring critique in `artifacts`. Use a path also in `paths`, or the literal `"$RUN/exports/offer.txt"` for a run export. For export-only work including non-Git projects use `"paths": []` with those exports. A Quick label edit can use `"paths": ["label.txt"], "artifacts": []`.
- Bind every task ID and minimum risk in `tasks` (low, medium, high). Include all required work. Keep the table consistent. Reserve `-fixN` for corrections. High Assurance requires a high-risk task.
- Give each mandatory outcome exactly one row beginning `| AC1 |`, `| AC2 |` and so on, even in Quick. Include all worker starts, retries and independent reviews in the budget, with a final review reserve. A single low-risk edit without artifact critique can use budget 1 and reserve 0.

```markdown
<!-- mew-pro-contract
{
  "skill": "mew-kickoff-pro",
  "plan_id": "PLAN_ID",
  "revision": 1,
  "state": "draft",
  "planning_session": "PLANNING_SESSION",
  "references": [],
  "tasks": {"T1": "low"},
  "paths": ["label.txt"],
  "artifacts": [],
  "open_decisions": [],
  "pending_research": [],
  "ready_digest": null,
  "approval": null,
  "execution": null
}
-->
# Outcome and agreement

Workflow: Quick / Standard / High Assurance. Reason and risk trigger:
User-visible outcome:
Concrete success example:
Concrete failure example:
Exclusions and limits:

## Facts, choices and research

Confirmed facts/decisions (source and user confirmation; retain on revision):
Preferences proposed for this task (not authority):
Resolved research (primary source/project-relative reference, date, finding, uncertainty):
Open decisions and pending research (also list in contract until resolved):
Material challenge, consequence, simpler option and trade-off (or why none is warranted):
User's chosen outcome:

## Tasks and acceptance

| Outcome / mandatory criterion | Success and failure examples | Task / owner | Dependencies | Touched interfaces | Risk | Permitted sources, actions and destinations | Check / expected result | Evidence destination |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AC1 | Concrete positive and negative input → result | T1 / mew-pro-worker | none | project-relative artifact or interface | low/medium/high | bounded local reads/edits; external permissions explicit | runnable command or observable artifact check | docs/plans/mew-kickoff-pro/reports/PLAN_ID/RUN_ID/check-AC1-*.txt |

Every required outcome has a check and evidence destination. RUN_ID is allocated at execution; substitute the same chosen unused run ID in all destinations. Include applicable artifact checks and final-candidate evidence, independent reviews by risk, sources/destinations and stop rules in each task brief. Specify which temporary writes, locations and creation methods are permitted, if any. Declare input/data limits and any permitted external effects explicitly; absence of permission is not authorization.

## Execution limits and portable references

Task and fix-round budgets, elapsed-time limit and stop behavior:
Integration order and recoverable outcome requirements:
Independent plan review when high risk, complex dependencies or >5 tasks (report reference and findings resolved):
Applicable final artifact checks and independent final/security reviews by risk:
Glossary / ADR / stable decision-source references (project-relative; also list in contract `references`):
Exact copy requiring approval, once (inline here or one bound referenced file; otherwise none):
Known unavailable environments or checks (remain unverified):

## Revision agreement

Affected decisions reopened in this revision:
Confirmed decisions retained:
Presented approval revision and summary:
Execution starts in a fresh session with the user's own provider/model selection. This plan contains no provider requirement. Explicit user approval is recorded in the contract by the approval helper after the user responds.

<!-- mew-pro-records -->
# Non-authoritative observations

Mutable status notes, evidence links and reports only. Never place decisions, instructions, approval, approved copy or permissions here. Contract state is authoritative for workflow; notes cannot override it. New observations that affect agreement must reopen the affected decisions above the boundary.
```
