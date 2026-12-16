# Codex CLI · explicit Pro invocation

Use native skills and fresh subagents, with or without T3. Resolve the current provider/model from session status or explicit launch settings. If hidden, ask for the selection and mark runtime unverified. Ignore defaults and prior sessions. Do not transfer data beyond the user's authorization.

Before dispatch, check live role names and project overrides. Native definitions in `~/.codex/agents/mew-pro-*.toml` must have no model or effort pin. Restart after installing. Use the exact Pro role. If unavailable, use built-in `worker` for implementation or `default` for independent review/critique, and `explorer` only for read-only work. Give the fallback `roles/README.md` plus the exact Pro contract below this skill root. Record the actual native type. No legacy agents.

Every spawn, including research and retries, uses `fork_turns="none"`, explicit current `model` and a bounded brief. Recheck identity before resuming. A mismatch stops the route. Log requested and observed provider, model and effort separately. A successful spawn alone proves no runtime identity.

Choose `reasoning_effort` from live support. Low for lookup/mechanical, medium for specified work/research, high for hard work and reviews, xhigh for high-risk judgment. Use the highest supported level at or below target. If none fits, stop that route. Inherit effort only without per-child control. Use `scripts/model_route.py` when resolution is unclear. Never change models to obtain effort.
