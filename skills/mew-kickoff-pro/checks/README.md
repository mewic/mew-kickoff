# Check the delivered artifact

Read this index, then only the applicable guides. A mixed deliverable needs each applicable guide; skip individual criteria only with a reason consistent with the approved plan. These guides supplement its binding criteria and mandatory values, never relax them.

| Deliverable | Load | Evidence must come from |
| --- | --- | --- |
| Web or app | [web-apps.md](web-apps.md) | The intended user path on the candidate build |
| Automation | [automation.md](automation.md) | Controlled execution, failures and retries |
| Marketing or slides | [marketing-slides.md](marketing-slides.md) | The final export or accessible linked revision |
| Research | [research.md](research.md) | Primary evidence supporting actual claims |
| Business recommendation | [business.md](business.md) | Reproducible arithmetic and practical constraints |

Before checking, identify the actual deliverable by project-relative path and content fingerprint, or link plus immutable revision and inspection time. Open it with an authorized reader. A missing file, denied link, unavailable viewer or unknown revision is incomplete; a script, source draft or thumbnail cannot stand in for the delivered artifact. For a mutable link, capture an authorized local export and fingerprint it, or use a versioned artifact with an equivalent evidence gate. Do not claim a Git hash alone proves the remote revision. Do not enroll accounts or publish to obtain evidence.

Follow `execute.md`. Declare required artifacts in the approved plan. Register exports with `accept --paths` before checks. Keep actual commands, exit codes, observations and concise failure excerpts. A checklist, grep result or passing text recipe alone does not establish rendered, interactive or semantic correctness. An observation must identify the artifact, action, expected and observed result, and evidence location. Missing mandatory evidence remains unverified and blocks delivery.

## Independent artifact critique

Dispatch `mew-pro-critic` through the active adapter with **only** the final artifact/export, binding criteria including exact required copy, prices, dates and destinations, authorized primary references, report path and stop budget. Do not pass originating chat, author reasoning or a self-assessment as evidence. Supply enough reference material to evaluate the criteria independently. Record the actual role/model; an author checking their own work is not independent critique. If the role or artifact is inaccessible, mark the critique unverified.

Require a report beginning `status: pass`, `status: fail` or `status: unverified`, followed by criterion, artifact fingerprint/revision, concrete observation, evidence, finding and limit. Reserve a separate start with `pro_run dispatch --review C1 --final-review`. Record its verdict on all required artifacts with `pro_run review --review C1 --kind artifact --report "$RUN/critique.md"`. Use a new reservation for each retry. Task, integrated and security reviews remain separate duties. Count every unsuccessful critique (fail or unverified). Fix only within the approved agreement, re-export, register the revised artifact, rerun affected checks and give that actual revision to the critic. Never accept corrected speaker notes beside a stale slide. At **three unsuccessful critique rounds**, stop with status incomplete, unresolved findings and the next action; earlier run budgets and repeated-failure stop rules still apply. Do not reset the count on a new export.

After all fixes, assess the assembled candidate and complete planned suite using `execute.md`. Summarize every exit using `../summary.md`, including inaccessible artifacts and exhausted critique budgets.
