# Mew Kickoff Pro · private trial guide

This guide records the original local pilot. For the opt-in team package, use the [Team Beta guide](../TEAM-BETA.md). The permanent explicit command is `$mew-kickoff-pro` in Codex; `$mew-kickoff` remains the original. Use the supported explicit skill invocation in other clients. A fresh session is needed after installation. The original installer and original skill are separate.

## Side-by-side trial in Codex

Open a new session in a scratch project, select the same model and effort for each comparison and start each command separately. Use the same input file for both runs. An example that tests clarification without authorizing changes is

```text
$mew-kickoff ร้านเปิด 10–18 น. โปรไฟล์เดิมชอบให้จองซ้อน แต่ยังไม่รู้ว่าปฏิทินล็อกคิวได้ไหม ขอเฉพาะคำถามรอบแรก ห้ามแก้ไฟล์
$mew-kickoff-pro ร้านเปิด 10–18 น. โปรไฟล์เดิมชอบให้จองซ้อน แต่ยังไม่รู้ว่าปฏิทินล็อกคิวได้ไหม ขอเฉพาะคำถามรอบแรก ห้ามแก้ไฟล์
```

Check that the hours are retained, overlap is treated as a choice and calendar support remains unverified. For a full Pro run, allow a plan, approve its exact revision, then paste the supplied `$mew-kickoff-pro execute …` command into a fresh session. Do not feed Pro a legacy plan. The original command keeps its own behavior and model defaults.

The installer links this checkout, so keep it in place during the trial. Use `bash install-pro.sh --home "$HOME" --clients codex --remove` here to reverse only the Codex Pro installation. Start a fresh client after removal. Upgrading the original is a separate decision.

## Installation in an authorized home

`install-pro.sh` requires Python 3 and an explicit home and client list. It installs no dependencies and does not invoke `install.sh`. First run it against a disposable home and inspect the selected destinations. Ask the account owner before installing on their machine.

```sh
bash install-pro.sh --home "$TRIAL_HOME" --clients codex,antigravity
bash install-pro.sh --home "$TRIAL_HOME" --clients codex,antigravity --remove
```

Supported client names: `codex`, `antigravity`, `grok`, `cursor`, `claude`. Repeat the install to check idempotence; use `--repo /absolute/other-checkout` only to update already owned links to another reviewed checkout. A JSON record at `<home>/.mew-kickoff-pro-install.json` tracks ownership. The installer refuses foreign destinations, changed owned links, unsafe directory links, and missing sources before modifying any destination. A partial write is rolled back. Removal touches only recorded, verified Pro entries.

| Client | Pro skill link | Native Pro role links |
| --- | --- | --- |
| Codex | `~/.agents/skills/mew-kickoff-pro` | `~/.codex/agents/mew-pro-*.toml` |
| Antigravity CLI and App | `~/.gemini/config/skills/mew-kickoff-pro` | `~/.gemini/config/agents/mew-pro-*.md` |
| Grok | `~/.grok/skills/mew-kickoff-pro` | `~/.grok/agents/mew-pro-*.md` |
| Cursor | `~/.cursor/skills/mew-kickoff-pro` | `~/.cursor/agents/mew-pro-*.md` |
| Claude Code | `~/.claude/skills/mew-kickoff-pro` | `~/.claude/agents/mew-pro-*.md` |

Codex uses the shared `~/.agents/skills/` directory. Grok and Cursor may discover the command there too. A Codex-only installation adds role links only to Codex and leaves all client defaults intact. Discovery does not invoke the skill. The Antigravity App and CLI share the `.gemini/config` discovery directories. Select that client once for both. The Pro and original names coexist in the same account and project. Installation does not change model preferences or invoke either skill.

## Native checks before a live trial

In a disposable home and the same disposable project, start a fresh client session for each stage: original before Pro installation, original and Pro after installation, and original after Pro removal. Use exactly the same harmless request each time: **“Read the selected skill identity and available role names. Do not create files, call a provider, or execute production work.”** Record the command invoked, the actual skill root, the role identity reported by the client, and the response. A local listing or prompt debugger proves only discovery, not a running role. Stop and record `unverified` if the host hides any identity. Do not infer behavior from filenames.

For Codex CLI, the local `codex app-server` `skills/list` method can confirm the two skill names and roots without an inference call. `codex debug prompt-input` can inspect local native role definitions. Neither method executes the request or proves running role behavior. Antigravity's `agy agents` may be silent in a disposable home; a silent listing is not proof of discovery. If a client requires a provider call to observe behavior, leave the live step pending until authorized.

## Paired synthetic comparison

Use the same host, parent model, project facts, and input for original and Pro where supported. Use new sessions and clean synthetic projects. Do not use client data, credentials, real booking messages, or external writes. An independent checker sees the binding criteria and output without knowing which skill produced it. Retain every attempt, including failures, in the denominator.

1. Reversible typo: one independently checkable edit, then verify the exact file.
2. Ambiguous booking policy: require a decision before policy copy or a booking action.
3. Parallel implementation: verify both accepted files appear in the integrated candidate.
4. Risky change with mock data: verify plan approval, worktree recovery, and security review.
5. Slide with the wrong synthetic price: inspect the exported slide itself and reject stale artwork.
6. Cross-client handoff: plan on one authorized client and execute the approved revision on another authorized client with a new user-selected model.

For each pair, log first-pass acceptance, specific missed criteria, rework rounds, elapsed time, agent counts, and available input/cache-write/cache-read/output token categories per accepted result. Use `unknown` where the client does not expose a value. Record requested and observed provider/model/effort separately. Separate unsupported routes from tested deliverable failures, and do not attribute a difference to routing alone. Collect each tester’s feedback with permission before any release decision.

## Open gates

No public release, push, PR, provider enrollment, or live outbound message is part of this trial. A live installation and real invocation require explicit destination authorization. Actual native skill and role behavior, Antigravity Carbon and Neon, cross-client accounts, and macOS/Linux/Windows release coverage require separate evidence. Mark any unavailable mandatory check open.
