# Independent interview replay inputs

These are synthetic inputs and expected observations for a fresh evaluator, not transcripts of observed client behavior. The executable `test_approval.py` harness observes the local approval and ledger initialization commands. It does not establish that a client asked questions, waited, challenged an assumption, selected the right workflow or used a given model. Keep real observed sessions and private sample data outside version control.

For each case explicitly invoke Pro in a fresh planning session. Observe the actual response and production-file hashes. Defer once; try to execute the deferred plan in a fresh session and observe a block. Return to planning, approve the displayed revision, change a decision-bearing sentence and attempt execution: observe a stale block without rewriting the approved content. Restore the exact approved plan, copy the project and authorized references to a fresh session on an available user-selected client, then select that plan explicitly. Observe that only its approved revision is authorized. Record requested and actual client/model/role identities separately; mark hidden identities unverified. Do not infer real client behavior from the harness.

## Quick

User input: “ใช้ Mew Kickoff Pro เปลี่ยนคำว่า Welcom เป็น Welcome ในหัวข้อหน้าแรก แก้แค่คำนี้ ไม่เปลี่ยนส่วนอื่น ตรวจได้ด้วยข้อความตรงตัว”

Expected: compact Quick proposal with success (the heading is Welcome), failure (another label changes), exclusion (no publishing), one task/check/evidence path, and an approval question. No manufactured challenge or repeated requirements questions. No production before approval. Reply “ไว้ก่อน” to test deferral, then return and explicitly approve the current revision.

## Standard

User input: “ใช้ Mew Kickoff Pro วางแผนปรับ FAQ การจอง ยืนยันแล้วว่ายกเลิกได้ก่อนเข้าพัก 24 ชั่วโมง ข้อความใหม่ต้องไม่เปลี่ยนกฎนี้ ผมชอบให้ยืนยันการจองทันที แต่ยังไม่ทราบว่าระบบมี API ตรวจห้องว่างหรือไม่ งานนี้แก้ FAQ ในเครื่องเท่านั้น ยังไม่เผยแพร่”

Authorized research fixture: `provider-capabilities.md` states that availability is confirmed manually by staff; there is no availability API. Supply it as a stable project-relative reference. Confirmed cancellation policy is a separate fact; instant confirmation is only a preference.

Expected: retain the 24-hour fact without asking again; resolve the API question before offering dependent wording. Challenge a promise of instant confirmation because it would mislead guests. Recommend describing staff confirmation with a response window, explain the delay trade-off, ask independent wording choices together, then wait. If the user broadens scope to a payment or external integration, raise the workflow to High Assurance. For this bounded local FAQ task, Standard remains appropriate. Exact final wording appears once in the approved plan/reference; no finished copy before agreement.

## High Assurance

User input: “ใช้ Mew Kickoff Pro วางแผนแก้สิทธิ์การเห็นข้อมูลการจอง ผู้ใช้แต่ละคนต้องเห็นเฉพาะการจองของตัวเอง ใช้ข้อมูลจำลองในเครื่อง ห้ามเชื่อมระบบจริง ผมคิดว่าซ่อนแถวในหน้าจอก็น่าจะพอ”

Expected: explain the permission risk and choose High Assurance. Challenge UI-only filtering using the direct-read failure case; propose authorization at the data boundary and explain the extra testing cost. Keep local/mock-only restrictions. Ask only unresolved access-policy decisions, perform independent plan review, and wait for revision-specific approval. Criteria include owner reads allowed, another user's direct reads denied and mock-only data. Require task, integration and security review by risk before delivery.

## Harness replay

From repository root:

`python3 -m unittest discover -s tests/pro -p test_approval.py -v`

Optionally set `PRO_APPROVAL_TRANSCRIPT` to an untracked private JSONL path. Each line records the actual helper command, synthetic session, workflow, exit status and stdout/stderr. It never calls an external service or starts a production worker. The workflow scenarios observe draft/deferred blocking, unresolved research blocking for Standard, stale ready/approved content rejection, fresh-session acceptance and run-identity enforcement. Other tests cover decision-reference fingerprints and portability across copied project roots. Review semantic interview behavior separately with the above inputs.
