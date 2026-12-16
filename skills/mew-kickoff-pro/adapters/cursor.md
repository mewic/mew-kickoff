# Pro adapter: Cursor

Invoke `mew-kickoff-pro` explicitly in a Cursor chat, and execute the selected approved plan in a fresh chat. Read the active chat's provider and model at kickoff and again at execute. A cross-client plan does not carry its planning model. Keep authorized project content in its approved destinations.

Pro-only definitions live in `agents/pro/cursor/mew-pro-*.md` and are intended for `~/.cursor/agents/`. Inspect the live `Task` subagent type list: if the exact Pro name appears, dispatch that type with `model: inherit` and the bounded Pro brief. If it does not appear, use `generalPurpose` (or read-only `explore`) with `model: inherit`, load the exact Pro contract from `~/.cursor/skills/mew-kickoff-pro/roles/`, and record the actual generic identity. Never select a legacy `mew-*` role. Verify the model option is supported by the live tool schema; if inheritance cannot be requested or observed, record the exact gap and stop the unsupported route.

Cursor's per-child effort control is unestablished here. Inherit session effort and record requested versus observed values. Use the same rule for retries, workers, researchers, explorers, critics and reviewers. A reported provider/model mismatch stops the route; hidden runtime identity is unverified. T3 is optional.
