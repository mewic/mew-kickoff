# Pro adapter: Claude Code

Invoke `/mew-kickoff-pro` explicitly and execute an approved selected plan in a fresh Claude Code session. Check the current host and session model at kickoff and again before execute. Claude Code alone keeps family selection for child roles. The user's model selection for the new execute session is independent of the planning session; the family assignments below are the accepted Claude exception.

Install `agents/pro/claude/mew-pro-*.md` as separate names under `~/.claude/agents/`. They contain the Pro contracts and never refer to a legacy role. Start a new session after agent-file installation or edits. Dispatch named Pro workers/reviewers with the Agent tool. Built-in Explore or general-purpose dispatches must name the intended Claude family explicitly; never rely on an omitted model field for those. Use a Pro worker contract for research. Keep retries on the same Pro role and check for reported mismatches.

| Pro role | Claude family | Preferred effort |
| --- | --- | --- |
| worker, reviewer | sonnet | high |
| worker-heavy, reviewer-heavy | opus | xhigh |
| worker-mech | haiku | low |
| critic | opus | high |
| read-only explorer | haiku or sonnet by task difficulty | low or high |

Use the highest supported effort at or below the preference; if the child has no effort control, report inherited effort. Record requested and observed family/effort separately. Hidden runtime identity remains unverified. A reported mismatch stops that route. T3 is optional.
