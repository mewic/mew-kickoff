# Execute an approved Pro plan

Require a fresh session, the user's selected provider/model and an explicitly selected Pro plan. Read its bound references, active adapter, `roles/README.md` and only the needed contracts. Stop on a missing, deferred, stale or incompatible agreement. Never infer approval from chat, preferences or a legacy plan.

## Quick example

From the project root, set `PRO` to this skill directory, `ID` to the selected filename stem, `SESSION` to the actual fresh session label and `RUN_ID` to an unused run ID. IDs use 1–128 letters, digits, underscores, dots or hyphens, starting alphanumeric. Use private files and serialize ledger commands. Run one step at a time and stop on error.

This example assumes one approved low-risk label correction in `a.txt`, one AC row, no separate artifact and one worker start. Use the approved budget and criteria for your plan. The shell functions also serve the examples below.

```sh
umask 077
PLAN="docs/plans/mew-kickoff-pro/$ID.md"
RUN="docs/plans/mew-kickoff-pro/reports/$ID/$RUN_ID"
pro_state() {
  python3 "$PRO/scripts/approval.py" "$1" "$PLAN" --project . --plan-id "$ID" --session "$SESSION" --run-id "$RUN_ID"
}
pro_run() {
  python3 "$PRO/scripts/execution.py" --project . --plan "$PLAN" --plan-id "$ID" --run-id "$RUN_ID" --session "$SESSION" "$@"
}
pro_state check
pro_run init --budget 1 --reserve 0
pro_run dispatch --task T1
```

Only now start the worker. Require the worker report `$RUN/T1.md` to start with `status: pass` then `write-scope: clean` on line 2 before acceptance. Inspect the edit and the evidence yourself. For this example the entire expected file is `Welcome` with one trailing newline.

```sh
pro_run accept --task T1 --risk low --report "$RUN/T1.md" --paths a.txt
pro_run check --criterion AC1 -- python3 -c 'from pathlib import Path; assert Path("a.txt").read_bytes() == b"Welcome\n"'
pro_run gate --write-scope clean
pro_state verified
pro_state delivered
```

## Write boundaries

Apply the approved destinations **and methods** to everyone, including yourself. Pass them and the required report headers in every brief. Use inline commands. Scratchpad helpers, temporary probes, ignored files and test databases need explicit permission even if deleted. If only a specified test may create a database, use that test. Do not create extra fixtures in the same directory.

Before acceptance and the final gate, inspect reports, actual commands and available tool history for writes across the run, including failed attempts and your own. Record the evidence in reports or plan observations. A clean Git diff alone cannot show transient writes. Use `pro_run gate --write-scope unverified` and stop on missing evidence. Use `pro_run gate --write-scope violation` immediately for a known breach, even if reported only in prose or already cleaned up. Preserve the evidence, disclose the breach and stop this run. Do not overwrite a finding or retry it away. Resume an unverified audit only with evidence. A violation requires a new approved revision and run.

Only attest clean after checking the whole run. The ledger checks declarations, not system calls. A new dispatch, integration, review or check invalidates the attestation. Existing runs without new headers require manual inspection of historical actions before any clean attestation.

## Scope and recovery

`init` alone creates a private run, snapshots approved inputs and moves approved → executing. It derives every mandatory ID from the approved `| AC1 | … |` rows. Optional `--criteria AC1,AC2` must match exactly. The approved `tasks` map fixes required task IDs and minimum risks, including corrections. Use the plan's total dispatch cap and reserve capacity for final reviews. A failed or interrupted transition requires inspection of both records. Never reset, force-clean or silently migrate an old run.

- **Git** requires a committed worktree root. `paths` lists exact authorized files including future additions. The ledger keeps the base commit, approved files' original bytes and modes, accepted changes including deletions, and dispatch and integration fingerprints. Snapshots are private copies. Use the recorded modes when recovering. An aggregate of index identities and filesystem metadata detects ordinary out-of-scope edits without saving unrelated names or contents. It excludes Pro control storage and untracked ignored files. Check actual diffs and any ignored deliverables explicitly. The index entries for approved paths are part of the candidate. A staged version diverging from the working version blocks delivery. Preserve both and resolve deliberately.
- **Artifacts** in the approved `artifacts` list are required. Use an authorized project path or a literal `$RUN/exports/name` in the plan. The latter expands to this run's project-relative export. With `paths: []`, only run exports are covered. This works without Git and never enumerates the project. Accept each export as a changed file. No unrelated edit is needed.
- **Resume** with `pro_run verify` using the recorded identity. It checks approval, files, snapshots and task reports. Stop on discrepancies and preserve work. After verification, set `SESSION` to the actual new ID and use `pro_run rebind --previous-session OLD`. A verified run can be rebound only to finish delivery after the gate passes again. It cannot resume production. Reopen changed decisions through `revise` and obtain renewed approval.

## Dispatch and integrate

Before **every** worker start or retry, reserve it with `pro_run dispatch --task T1`. Include the Pro role, actual host identity, plan ID/revision, verbatim Global Constraints, bounded task, criteria, dependencies, risk, interfaces, permitted sources/actions/destinations, checks, stop rules and report path. No nested delegation, unapproved external writes or sensitive data leaving the project. Require full local evidence and a reply of at most 150 words naming blockers and unverified mandatory items. Use separate worktrees for concurrent writers. Otherwise serialize.

Inspect actual hunks against the dispatch base including staged changes, all new content, worker commands, exit codes and concise failure excerpts. Integrate accepted work before dependent dispatches. Preserve uncommitted files and unretained worktrees. `accept` requires every actual changed path. Before acceptance preserve any partial output in isolation and restore the verified baseline only with authorization. A retry uses the same task ID and a new reservation. After acceptance, dispatch and accept corrections with a fresh ID such as `T1-fix1`, linked to T1 in its report. Keep the original planned task count. Never accept unexplained drift.

## Reviews and mixed work

Reserve each independent start, including every retry, with `pro_run dispatch --review R1` and a unique ID. Add `--final-review` for final reviewers to use reserved capacity. One actual start may supply distinct reports for several duties on the same candidate. The artifact critic requires a separate start with only the final artifacts, binding criteria and authorized references. Load `checks/README.md` and applicable guides. Every declared artifact needs independent critique even at low risk.

For example, after `pro_state check`, use `pro_run init --budget 5 --reserve 3` and `pro_run dispatch --task T1` for a high-risk edit plus export. After worker verification and integration, use the following commands. Stop after each dispatch to obtain the real independent reports. For export-only work omit `a.txt` and its criterion, then apply the approved risk level.

```sh
pro_run accept --task T1 --risk high --report "$RUN/T1.md" --paths a.txt "$RUN/exports/offer.txt"
pro_run dispatch --review R1 --final-review
pro_run review --review R1 --kind task --task T1 --report "$RUN/task.md"
pro_run review --review R1 --kind integrated --report "$RUN/integrated.md"
pro_run dispatch --review S1 --final-review
pro_run review --review S1 --kind security --report "$RUN/security.md"
pro_run dispatch --review C1 --final-review
pro_run review --review C1 --kind artifact --report "$RUN/critique.md"
```

Low risk uses worker verification and final assessment. Medium and high require scoped independent task checks and integrated review. High adds a separate independent security reviewer. Use fresh reviewers distinct from authors. Pass the two fields returned by the review dispatch to that reviewer. Require these first four lines in every run-root review file, using the actual values and one status (`pass`, `fail`, `unverified`).

```text
status: pass
candidate: <dispatch fingerprint>
review: <dispatch review ID>
write-scope: clean
```

Follow with observations, evidence, findings and limits. Missing or mismatched evidence requires a new review reservation. A corrected report for the same duty may reuse its path. Archives retain all attempts. No self-certification. After three failed or unverified critiques across exports, stop incomplete. Respect earlier budget or repeated-failure stops.

## Final candidate

Resolve findings before the complete suite. For each mandatory criterion run `pro_run check --criterion AC1 -- COMMAND ARG...` using its approved, read-only command. Use sanitized arguments and bounded UTF-8 output without credentials or private data. Record reproducible commands and concise observations in authorized task reports or plan observations. The helper streams output, retaining only the command digest, result and exit code. A failed launch, invalid encoding, interruption, changed candidate or later failure invalidates an earlier pass.

Recheck actual revised artifacts. After any accepted edit rerun checks and required reviews against the assembled candidate. Only the latest result per duty and criterion on that candidate counts. Missing evidence, inaccessible revisions, unknown run files and changed evidence block completion. Run `pro_run gate --write-scope clean`, then `pro_state verified` and `pro_state delivered` only for the actual result. Both transitions repeat the gate. Use `summary.md` on every exit, including blocked and incomplete runs. Write the summary in plan observations or chat.
