---
name: mew-kickoff-pro
description: Mew Kickoff Pro. Explicitly invoke this independent discuss-to-delivery workflow; use execute with a selected approved Pro plan in a fresh session.
disable-model-invocation: true
metadata:
  author: mew
  short-description: Discuss, approve, execute and verify a portable plan
---

# Mew Kickoff Pro

## Identity and routing

This is the independent `mew-kickoff-pro` skill. In Codex, `$mew-kickoff-pro` selects this root; `$mew-kickoff` selects the original sibling. Match the whole command name, never a prefix. Other clients use their supported explicit invocation. Do not activate Pro implicitly, alias either command, migrate an existing plan, change defaults or edit the original skill, roles, installer or links. Installing or removing Pro must preserve the original command and configuration.

Resolve the host and active session model before planning and again before execution; read only the matching `adapters/{codex,claude,antigravity,grok,cursor}.md`. The user selects provider and model independently in the execution session. Only Claude Code uses family routing. Other clients retain the active session model for all roles, including retries and review, adjusting effort only as supported. If identity cannot be verified, record that limit; a mismatch stops that route. Never guess or silently switch models or providers. T3 is optional.

Route by the arguments after the exact skill name:

- No `execute` argument: load `interview.md` and `plan-template.md`. Discuss the requested outcome, resolve open decisions, propose the workflow, then wait for approval. Quick also waits; explicit Pro invocation has no direct-production off-ramp. Conduct Mew's interview in plain Thai. An optional interview skill is not a required dependency; use the built-in interview when unavailable.
- `execute <project-relative-plan-path>`: execution starts only in a fresh session, after the user explicitly selects a compatible Pro plan. Load `execute.md` and its shared loop, the selected plan and only its applicable project references. Require Pro identity, matching plan ID, approved revision and valid state before production. Missing, stale, deferred or inconsistent approval blocks execution. If this session performed the interview, provide the fresh-session invocation and stop.
- Missing or ambiguous routing information: clarify without production. Never silently resume a legacy plan. A missing required module blocks its route; do not substitute the original skill.

## Storage and role boundaries

Keep plans under `docs/plans/mew-kickoff-pro/<date>-<slug>.md` in the target project. Select an unused numeric suffix on collision; never overwrite a plan. The standard-library helper `scripts/paths.py <project-root> <date>-<slug>` reserves an empty plan atomically and prints its project-relative path. Fill it using the plan template. The resulting filename stem is the plan ID. Store each run's evidence under `docs/plans/mew-kickoff-pro/reports/<plan-id>/<run-id>/`, choosing an unused run ID. Keep references project-relative; refer to the project's glossary and ADRs instead of copying them. Approval binds one revision of the decision-bearing content.

Read `roles/README.md` and only the contract needed for the dispatch:
`mew-pro-worker`, `mew-pro-worker-heavy`, `mew-pro-worker-mech`, `mew-pro-reviewer`, `mew-pro-reviewer-heavy` or `mew-pro-critic`.
Native wrappers, where needed, must have unique Pro filenames and internal names. Never invoke a legacy `mew-worker` or `mew-reviewer` as a Pro role. If a native Pro role is unavailable, follow only an explicitly documented adapter fallback that loads the Pro contract and records the actual role identity; otherwise stop. Never invent a running-agent result.

## Non-negotiable gates

- Before agreement, write only planning artifacts. No production, external action or finished copy. Changed user-visible scope, behavior, data use, price, destination or acceptance reopens the affected decisions.
- Workers receive a bounded approved task and cannot delegate. Use one worktree per concurrent writing task; serialize when isolation is unavailable. Preserve dirty work and recoverable outcomes. Keep sensitive data within the authorized project.
- Tests precede implementation when a spec exists. Assemble accepted work before dependent checks. Review actual content; require independent review at medium and high risk, plus independent security review at high risk.
- Load only applicable `checks/` guidance and `summary.md` when assessing and reporting a deliverable. Every mandatory criterion needs evidence against the final candidate. Missing or stale evidence remains incomplete. Budgets are hard stops, never permission to mark an unfinished check passed.
- This is Mew's private trial: no push, PR, shared release, public logs, publishing, live outbound messages, new provider enrollment or automatic crossover. Keep private telemetry and sample client data out of version control. Installation outside the authorized worktree needs explicit destination authorization.
