"""Deterministic approval harness; not a live client/interview observation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / 'skills/mew-kickoff-pro/scripts/approval.py'
PLAN_ID = '2026-12-15-example'


def document(workflow='Quick', paths=(), artifacts=('$RUN/exports/label.txt',)):
    contract = dict(skill='mew-kickoff-pro', plan_id=PLAN_ID, revision=1,
                    state='draft', planning_session='planning-1', references=[],
                    paths=list(paths), artifacts=list(artifacts), tasks={'T1': 'low'}, ready_digest=None, approval=None, execution=None,
                    open_decisions=[], pending_research=[])
    return ('<!-- mew-pro-contract\n' + json.dumps(contract) + '\n-->\n'
            '# Agreement\nWorkflow: ' + workflow + '\n'
            'Outcome: correct the visible label. Failure: another label changes.\n'
            'Task T1: owner mew-pro-worker; dependencies none; interface label.txt; risk low.\n'
            'Allowed: local edits. Excluded: publishing. Check: exact label and unchanged neighbor.\n'
            '| AC1 | Exact approved label and unchanged neighbor | T1 | check.txt |\n'
            'Evidence: docs/plans/mew-kickoff-pro/reports/' + PLAN_ID + '/RUN/check.txt\n'
            '<!-- mew-pro-records -->\nNo authoritative decisions below this line.\n')


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        self.plan = self.project / 'docs/plans/mew-kickoff-pro' / (PLAN_ID + '.md')
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(document())

    def run_gate(self, command, ok=True, session='execute-2', extra=()):
        args = [sys.executable, str(SCRIPT), command, str(self.plan),
                '--project', str(self.project), '--plan-id', PLAN_ID, '--session', session, *extra]
        if command == 'init':
            args = [sys.executable, str(SCRIPT.with_name('execution.py')), 'init',
                    '--plan', str(self.plan.relative_to(self.project)), '--project', str(self.project),
                    '--plan-id', PLAN_ID, '--session', session, '--budget', '2', '--reserve', '1', *extra]
        result = subprocess.run(args, text=True, capture_output=True)
        transcript = os.environ.get('PRO_APPROVAL_TRANSCRIPT')
        if transcript:
            with open(transcript, 'a') as output:
                output.write(json.dumps(dict(test=self.id(), workflow=getattr(self, 'workflow', None), command=command, session=session,
                                            extra=extra, exit=result.returncode,
                                            stdout=result.stdout, stderr=result.stderr)) + '\n')
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        return result

    def metadata(self):
        return json.loads(self.plan.read_text().split('\n', 1)[1].split('\n-->', 1)[0])

    def update(self, **fields):
        content = self.plan.read_text()
        metadata = self.metadata()
        metadata.update(fields)
        self.plan.write_text('<!-- mew-pro-contract\n' + json.dumps(metadata) + '\n-->' + content.split('\n-->', 1)[1])

    def approve(self):
        self.run_gate('ready', session='planning-1')
        self.run_gate('approve', session='planning-1', extra=('--approval', 'User: approve revision 1'))

    def test_workflow_scenarios_wait_defer_stale_and_fresh_resume(self):
        for index, workflow in enumerate(('Quick', 'Standard', 'High Assurance')):
            with self.subTest(workflow=workflow):
                self.workflow = workflow
                self.plan.write_text(document(workflow))
                if workflow == 'Standard':
                    self.plan.write_text(self.plan.read_text().replace('# Agreement',
                        '# Agreement\nConfirmed: bookings cancel until 24h before arrival.\n'
                        'Preference proposal: promise instant confirmation. Research pending: availability API exists.'))
                self.run_gate('check', ok=False)
                self.run_gate('init', ok=False, extra=('--run-id', f'run-{index}'))
                if workflow == 'Standard':
                    self.update(pending_research=['Availability provider capability'],
                                open_decisions=['Whether to promise instant confirmation'])
                    self.run_gate('ready', ok=False, session='planning-1')
                    self.update(pending_research=[], open_decisions=[])
                    self.plan.write_text(self.plan.read_text().replace(
                        'Preference proposal: promise instant confirmation. Research pending: availability API exists.',
                        'Research: provider has no availability API. Confirmed: describe staff confirmation.'))
                self.run_gate('ready', session='planning-1')
                self.run_gate('defer', session='planning-1')
                self.run_gate('check', ok=False)
                self.run_gate('init', ok=False, extra=('--run-id', f'run-{index}'))
                self.run_gate('revise', session='planning-1')
                self.run_gate('ready', session='planning-1')
                ready = self.plan.read_text()
                self.plan.write_text(ready.replace('correct the visible label', 'change the price'))
                self.run_gate('approve', ok=False, session='planning-1', extra=('--approval', 'approve'))
                self.plan.write_text(ready)
                self.run_gate('approve', session='planning-1', extra=('--approval', 'User explicitly approves revision 2'))
                approved = self.plan.read_text()
                self.run_gate('check', ok=False, session='planning-1')
                self.plan.write_text(approved.replace('correct the visible label', 'change the destination'))
                self.run_gate('check', ok=False)
                self.plan.write_text(approved)
                self.run_gate('check')
                self.assertEqual(self.plan.read_text(), approved, 'resume check must not rewrite content')
                self.plan.write_text(approved + 'Observed evidence may change.\n')
                self.run_gate('check')
                self.run_gate('init', extra=('--run-id', f'run-{index}'))
                self.run_gate('check', extra=('--run-id', f'run-{index}'))
                self.run_gate('check', ok=False, session='other-session', extra=('--run-id', f'run-{index}'))
                self.run_gate('check', ok=False, extra=('--run-id', 'wrong-run'))

    def test_references_are_portable_bound_and_confined(self):
        ref = self.project / 'decisions.md'
        ref.write_text('Confirmed policy')
        self.update(references=['decisions.md'])
        self.approve()
        self.run_gate('check')
        ref.write_text('Changed policy')
        self.run_gate('check', ok=False)
        for refs in (['../escape'], ['/etc/passwd'], ['missing.md'], ['decisions.md', 'decisions.md']):
            self.plan.write_text(document())
            self.update(references=refs)
            self.run_gate('ready', ok=False, session='planning-1')
        outside = Path(self.temp.name).parent / ('pro-outside-' + self.project.name)
        outside.write_text('outside')
        self.addCleanup(outside.unlink)
        (self.project / 'link.md').symlink_to(outside)
        self.update(references=['link.md'])
        self.run_gate('ready', ok=False, session='planning-1')

    def test_identity_ambiguity_and_invalid_states_fail_closed(self):
        for mutation in (
            lambda text: text.replace('"mew-kickoff-pro"', '"mew-kickoff"'),
            lambda text: text.replace('"plan_id":', '"skill":"mew-kickoff-pro","plan_id":'),
            lambda text: text.replace('"revision": 1', '"revision": true'),
            lambda text: text.replace('"state": "draft"', '"state": "approved"'),
            lambda text: text + '<!-- mew-pro-contract\n{}\n-->\n',
            lambda text: text + '<!-- mew-pro-records -->\n',
            lambda text: text.replace(PLAN_ID, '2026-12-15-other'),
        ):
            self.plan.write_text(mutation(document()))
            before = self.plan.read_text()
            self.run_gate('check', ok=False)
            self.assertEqual(self.plan.read_text(), before)
        self.plan.write_text(document())
        self.run_gate('approve', ok=False, extra=('--approval', 'prior chat approval'))
        self.run_gate('verified', ok=False)
        self.approve()
        self.run_gate('delivered', ok=False)
        self.run_gate('init', ok=False, extra=('--run-id', '../escape'))
        self.run_gate('init', extra=('--run-id', 'run-1'))
        self.run_gate('verified', ok=False, extra=('--run-id', 'wrong-run'))
        self.run_gate('verified', ok=False, extra=('--run-id', 'run-1'))
        self.run_gate('delivered', ok=False, extra=('--run-id', 'run-1'))
        self.run_gate('init', ok=False, extra=('--run-id', 'run-2'))

    def test_template_can_be_filled_and_ported_without_prior_chat(self):
        template = (REPO / 'skills/mew-kickoff-pro/plan-template.md').read_text()
        body = template.split('```markdown\n', 1)[1].split('\n```', 1)[0]
        body = body.replace('PLAN_ID', PLAN_ID).replace('PLANNING_SESSION', 'planning-1')
        self.plan.write_text(body)
        (self.project / 'glossary.md').write_text('Booking: a staff-confirmed reservation.')
        self.update(references=['glossary.md'])
        self.approve()
        # A fresh process with a different project root reads only the plan and references.
        import shutil
        with tempfile.TemporaryDirectory() as moved:
            destination = Path(moved).resolve()
            shutil.copytree(self.project / 'docs', destination / 'docs')
            old_project, old_plan = self.project, self.plan
            self.project = destination
            self.plan = destination / 'docs/plans/mew-kickoff-pro' / (PLAN_ID + '.md')
            self.run_gate('check', ok=False, session='different-client-2')
            shutil.copy2(old_project / 'glossary.md', destination / 'glossary.md')
            self.run_gate('check', session='different-client-2')
            self.project, self.plan = old_project, old_plan

    def test_scope_and_mandatory_mappings_bind_the_approved_revision(self):
        for field in (dict(paths=['../other']), dict(paths=['docs/plans/mew-kickoff-pro/old']),
                      dict(artifacts=['$RUN/ledger.json']), dict(paths=[], artifacts=[])):
            self.plan.write_text(document())
            self.update(**field)
            self.run_gate('ready', ok=False, session='planning-1')
        self.plan.write_text(document().replace('| AC1 |', '| Other |'))
        self.run_gate('ready', ok=False, session='planning-1')
        self.plan.write_text(document())
        self.approve()
        self.update(paths=['another.txt'])
        self.run_gate('check', ok=False)
        self.update(paths=[], artifacts=['$RUN/exports/changed.txt'])
        self.run_gate('check', ok=False)

    def test_reapproval_and_revision_integrity(self):
        self.approve()
        self.update(revision=2)
        self.run_gate('check', ok=False)
        self.plan.write_text(document())
        self.approve()
        self.run_gate('revise', session='planning-3')
        state = self.metadata()
        self.assertEqual(state['revision'], 2)
        self.assertEqual(state['planning_session'], 'planning-3')
        self.assertIsNone(state['approval'])
        self.run_gate('init', ok=False, extra=('--run-id', 'run-1'))


if __name__ == '__main__':
    unittest.main()
