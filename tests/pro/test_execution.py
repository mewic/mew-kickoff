"""Scoped execution-ledger behavior in a disposable project."""
import json
import contextlib
import io
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_approval import document, PLAN_ID, SCRIPT as APPROVAL

SCRIPT = Path(__file__).resolve().parents[2] / 'skills/mew-kickoff-pro/scripts/execution.py'
sys.path.insert(0, str(SCRIPT.parent))
import execution


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name).resolve()
        subprocess.run(['git', 'init', '-q', str(self.project)], check=True)
        self.plan = self.project / 'docs/plans/mew-kickoff-pro' / (PLAN_ID + '.md')
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(document(paths=['a.txt', 'b.txt', 'new.txt'], artifacts=[]))
        (self.project / 'a.txt').write_text('a0\n')
        (self.project / 'b.txt').write_text('b0\n')
        subprocess.run(['git', 'add', '.'], cwd=self.project, check=True)
        subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                        'commit', '-qm', 'base'], cwd=self.project, check=True)
        self.approval('ready', 'planning-1')
        self.approval('approve', 'planning-1', '--approval', 'Approve revision 1')
        self.run_id = 'run-1'
        self.run = self.project / 'docs/plans/mew-kickoff-pro/reports' / PLAN_ID / self.run_id

    def approval(self, command, session, *extra):
        result = subprocess.run([sys.executable, str(APPROVAL), command, str(self.plan), '--project',
                                 str(self.project), '--plan-id', PLAN_ID, '--session', session, *extra],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def ledger(self, command, *extra, ok=True, session='execute-1'):
        args = [sys.executable, str(SCRIPT), command, '--project', str(self.project),
                '--plan', str(self.plan.relative_to(self.project)), '--plan-id', PLAN_ID,
                '--run-id', self.run_id, '--session', session, *extra]
        result = subprocess.run(args, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        return result

    def init(self, criteria='AC1', budget=4, reserve=1):
        self.ledger('init', '--criteria', criteria, '--budget', str(budget), '--reserve', str(reserve))

    def test_invalid_plan_and_run_ids_reject_before_directory_creation(self):
        for plan_id, run_id in (('bad/plan', self.run_id), (PLAN_ID, 'bad/run')):
            with self.subTest(plan_id=plan_id, run_id=run_id):
                args = ['execution.py', 'init', '--project', str(self.project),
                        '--plan', str(self.plan.relative_to(self.project)), '--plan-id', plan_id,
                        '--run-id', run_id, '--session', 'execute-1', '--criteria', 'AC1',
                        '--budget', '4', '--reserve', '1']
                with mock.patch.object(execution, 'new_directory') as create, \
                     mock.patch.object(sys, 'argv', args), \
                     contextlib.redirect_stderr(io.StringIO()), \
                     self.assertRaises(SystemExit) as stopped:
                    execution.main()
                self.assertEqual(stopped.exception.code, 1)
                create.assert_not_called()

    def gate(self, ok=True):
        return self.ledger('gate', '--write-scope', 'clean', ok=ok)

    def report(self, name, contents='status: pass\nReviewed file content and checks.\n'):
        path = self.run / name
        saved = json.loads((self.run / 'ledger.json').read_text())
        start = saved['dispatches'][-1] if saved['dispatches'] else {}
        status, _, body = contents.partition('\n')
        contents = f"{status}\nwrite-scope: clean\n{body}"
        if start.get('review'):
            contents = f"{status}\ncandidate: {start['base']}\nreview: {start['review']}\nwrite-scope: clean\n{body}"
        path.write_text(contents)
        return str(path.relative_to(self.project))

    def accept(self, task, paths, risk='low'):
        report = self.report(task + '.md')
        self.ledger('accept', '--task', task, '--risk', risk, '--report', report,
                    '--paths', *paths)

    def check(self, criterion, script='print("ok")'):
        self.ledger('check', '--criterion', criterion, '--', sys.executable, '-c', script)

    def contract(self, paths=(), artifacts=(), criteria=('AC1',), tasks=None):
        self.approval('revise', 'planning-1')
        text = self.plan.read_text()
        header, body = text.split('\n-->\n', 1)
        fields = json.loads(header.split('\n', 1)[1])
        if tasks:
            fields['tasks'] = tasks
        fields.update(paths=list(paths), artifacts=list(artifacts))
        body = body.split('<!-- mew-pro-records -->')[0].split('| AC1 |')[0]
        rows = ''.join('| ' + name + ' | Check the authorized outputs |\n' for name in criteria)
        self.plan.write_text('<!-- mew-pro-contract\n' + json.dumps(fields) + '\n-->\n' +
                             body + rows + '<!-- mew-pro-records -->\n')
        self.approval('ready', 'planning-1')
        self.approval('approve', 'planning-1', '--approval', 'Approve revision 2')

    def review(self, reservation, kind, task=None, status='pass', report=None):
        self.ledger('review', '--review', reservation, '--kind', kind,
                    *(['--task', task] if task else []), '--report',
                    report or self.report(reservation + '-' + kind + '.md', 'status: ' + status + '\n'),
                    ok=status == 'pass')

    def test_worker_scope_includes_deleted_probe_and_rejects_ambiguous_headers(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('changed')
        report = self.report('T1.md')
        for declaration in ('', 'write-scope: unverified', 'write-scope: clean\nwrite-scope: clean',
                            'write-scope: violation\nDeleted temporary script outside project.'):
            (self.project / report).write_text('status: pass\n' + declaration + '\n')
            result = self.ledger('accept', '--task', 'T1', '--risk', 'low', '--report', report,
                                 '--paths', 'a.txt', ok=False)
            self.assertIn('write-scope', result.stderr)
        self.report('T1.md')
        self.ledger('accept', '--task', 'T1', '--risk', 'low', '--report', report,
                    '--paths', 'a.txt', ok=False)

    def test_reviewer_cannot_waive_unapproved_sandbox_probe(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('changed')
        self.accept('T1', ['a.txt'], 'medium')
        self.check('AC1')
        self.ledger('dispatch', '--review', 'R1')
        report = self.report('review.md')
        path = self.project / report
        path.write_text(path.read_text().replace('write-scope: clean',
                        'write-scope: violation\nAdvisory: .sandbox DB outside approved checks.py'))
        result = self.ledger('review', '--review', 'R1', '--kind', 'task', '--task', 'T1',
                             '--report', report, ok=False)
        self.assertIn('write-scope', result.stderr)
        self.ledger('dispatch', '--review', 'R2', ok=False)

    def test_orchestrator_scope_requires_current_evidence_and_blocks_delivery(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('changed')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.ledger('gate', ok=False)
        self.gate()
        self.check('AC1')
        with self.assertRaisesRegex(ValueError, 'write-scope'):
            execution.validate_gate(self.project, self.plan, PLAN_ID, self.run_id, 'execute-1')
        self.gate()
        self.ledger('gate', '--write-scope', 'unverified', ok=False)
        with self.assertRaisesRegex(ValueError, 'write-scope'):
            execution.validate_gate(self.project, self.plan, PLAN_ID, self.run_id, 'execute-1')
        self.gate()
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.ledger('gate', '--write-scope', 'violation', ok=False)
        self.gate(ok=False)
        with self.assertRaisesRegex(ValueError, 'write-scope'):
            execution.validate_gate(self.project, self.plan, PLAN_ID, self.run_id, 'execute-1')

    def test_scope_stop_with_unintegrated_changes_is_session_bound(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('not integrated')
        (self.project / 'unexpected.txt').write_text('drift')
        before = (self.run / 'ledger.json').read_bytes()
        self.ledger('gate', '--write-scope', 'violation', session='wrong-session', ok=False)
        self.assertEqual(before, (self.run / 'ledger.json').read_bytes())
        result = self.ledger('gate', '--write-scope', 'violation', ok=False)
        self.assertIn('write-scope violation', result.stderr)
        self.assertEqual(json.loads((self.run / 'ledger.json').read_text())['write_scope'], 'violation')
        self.assertEqual((self.project / 'unexpected.txt').read_text(), 'drift')

    def test_stale_and_missing_review_cannot_reuse_an_old_pass(self):
        self.contract(paths=['a.txt'], artifacts=['a.txt'])
        self.init(budget=9, reserve=0)
        for i in (1, 2):
            task = 'T1' if i == 1 else 'T1-fix1'
            self.ledger('dispatch', '--task', task)
            (self.project / 'a.txt').write_text(str(i))
            self.accept(task, ['a.txt'])
            self.check('AC1')
            rid = 'C' + str(i)
            self.ledger('dispatch', '--review', rid)
            if i == 1:
                self.review(rid, 'artifact')
                self.gate()
            else:
                self.ledger('review', '--review', rid, '--kind', 'artifact', '--report',
                            str((self.run / 'C1-artifact.md').relative_to(self.project)), ok=False)
                self.gate(ok=False)
        self.ledger('dispatch', '--review', 'C3')
        self.review('C3', 'artifact')
        self.gate()
        self.ledger('dispatch', '--review', 'C4')
        self.ledger('review', '--review', 'C4', '--kind', 'artifact', '--report',
                    str((self.run / 'missing.md').relative_to(self.project)), ok=False)
        self.gate(ok=False)

    def test_authorized_file_staged_drift_blocks_delivery(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        path = self.project / 'a.txt'
        path.write_text('approved')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate()
        path.write_text('different')
        subprocess.run(['git', 'add', 'a.txt'], cwd=self.project, check=True)
        path.write_text('approved')
        self.ledger('verify', ok=False)
        self.gate(ok=False)
        self.assertEqual(subprocess.check_output(['git', 'show', ':a.txt'], cwd=self.project), b'different')

    def test_approved_minimum_risk_and_required_tasks(self):
        self.contract(paths=['a.txt', 'b.txt'], tasks={'T1': 'high', 'T2': 'low'})
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('changed')
        self.ledger('accept', '--task', 'T1', '--risk', 'low', '--report',
                    self.report('T1.md'), '--paths', 'a.txt', ok=False)
        self.accept('T1', ['a.txt'], risk='high')
        self.ledger('dispatch', '--task', 'T1-fix1')
        (self.project / 'a.txt').write_text('fixed')
        self.ledger('accept', '--task', 'T1-fix1', '--risk', 'low', '--report',
                    self.report('T1-fix1.md'), '--paths', 'a.txt', ok=False)

    def test_unfinished_task_or_failed_worker_prevents_delivery(self):
        self.contract(paths=['a.txt', 'b.txt'], tasks={'T1': 'low', 'T2': 'low'})
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('changed')
        self.ledger('accept', '--task', 'T1', '--risk', 'low', '--report',
                    self.report('T1.md', 'status: fail\n'), '--paths', 'a.txt', ok=False)
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate(ok=False)

    def test_old_standalone_start_cannot_strand_approved_revision(self):
        before = self.plan.read_bytes()
        attempt = subprocess.run([sys.executable, str(APPROVAL), 'start', str(self.plan),
                                  '--project', str(self.project), '--plan-id', PLAN_ID,
                                  '--session', 'execute-1', '--run-id', self.run_id], capture_output=True)
        self.assertNotEqual(attempt.returncode, 0)
        self.assertEqual(before, self.plan.read_bytes())
        self.approval('check', 'execute-1')
        self.init()
        self.ledger('verify')

    def test_invalid_recovery_session_preserves_plan_and_ledger(self):
        self.init()
        ledger = self.run / 'ledger.json'
        before = self.plan.read_bytes(), ledger.read_bytes()
        self.ledger('rebind', '--previous-session', 'execute-1', session='new client', ok=False)
        self.assertEqual(before, (self.plan.read_bytes(), ledger.read_bytes()))
        self.ledger('verify')

    def test_latest_attempt_blocks_after_launch_and_decode_failures(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        for command in ([str(self.project / 'missing-program')],
                        [sys.executable, '-c', 'import sys; sys.stdout.buffer.write(bytes([255]))']):
            with self.subTest(command=command):
                self.check('AC1')
                self.gate()
                self.ledger('check', '--criterion', 'AC1', '--', *command, ok=False)
                self.gate(ok=False)
                latest = json.loads((self.run / 'ledger.json').read_text())['checks'][-1]
                self.assertFalse(latest['passed'])
        self.check('AC1')
        self.gate()

    def test_verbose_utf8_check_saves_bounded_attributable_evidence(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1', 'print("x" * 8191 + "ไทย" * 10000)')
        evidence = next(self.run.glob('check-*.txt')).read_text()
        self.assertIn('command_sha256:', evidence)
        self.assertLess(len(evidence), 512)
        self.gate()

    def test_failed_critique_cap_spans_actual_revisions_and_stops_run(self):
        self.contract(paths=['a.txt'], artifacts=['a.txt'])
        self.init(budget=8, reserve=1)
        for index, status in enumerate(('fail', 'unverified', 'fail')):
            tid, rid = ('T1-fix' + str(index) if index else 'T1'), 'C' + str(index)
            self.ledger('dispatch', '--task', tid)
            (self.project / 'a.txt').write_text('revision ' + str(index))
            self.accept(tid, ['a.txt'])
            self.check('AC1')
            self.ledger('dispatch', '--review', rid)
            self.review(rid, 'artifact', status=status)
            self.gate(ok=False)
        self.ledger('dispatch', '--review', 'C4', '--final-review', ok=False)
        self.ledger('dispatch', '--task', 'T4', ok=False)
        self.gate(ok=False)

    def test_revised_export_invalidates_prior_evidence_and_requires_new_critique(self):
        self.contract(artifacts=['$RUN/exports/offer.txt'])
        self.init(budget=4, reserve=1)
        export = self.run / 'exports/offer.txt'
        name = str(export.relative_to(self.project))
        for tid, rid, text in [('T1', 'C1', '990'), ('T1-fix1', 'C2', '490')]:
            self.ledger('dispatch', '--task', tid)
            export.write_text(text)
            self.accept(tid, [name])
            self.gate(ok=False)
            self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c',
                        'from pathlib import Path; assert Path(' + repr(name) + ').read_text() == "490"',
                        ok=tid != 'T1')
            self.gate(ok=False)
            self.ledger('dispatch', '--review', rid, '--final-review')
            self.review(rid, 'artifact', status='fail' if tid == 'T1' else 'pass')
            self.gate(ok=tid != 'T1')
        self.assertEqual((self.run / 'snapshots/T1' / name).read_text(), '990')

    def test_review_reservation_required_before_archiving_and_bound_to_candidate(self):
        self.contract(paths=['a.txt', 'b.txt', 'new.txt'], tasks={'T1': 'low', 'T2': 'low'})
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        report = self.report('review.md')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', report, ok=False)
        self.assertFalse((self.run / 'review-evidence').exists())
        self.ledger('dispatch', '--review', 'R1')
        self.ledger('dispatch', '--review', 'R1', ok=False)
        self.ledger('dispatch', '--task', 'T2')
        (self.project / 'b.txt').write_text('fixed\n')
        self.accept('T2', ['b.txt'])
        self.ledger('review', '--review', 'R1', '--kind', 'task', '--task', 'T1',
                    '--report', report, ok=False)
        self.assertFalse((self.run / 'review-evidence').exists())

    def test_out_of_run_review_rejected_before_archival(self):
        old = self.run.parent / 'old' / 'review.md'
        old.parent.mkdir(parents=True)
        old.write_text('status: pass\nPrivate previous evidence\n')
        self.init()
        self.ledger('dispatch', '--review', 'R1', '--final-review')
        before = (self.run / 'ledger.json').read_bytes()
        self.ledger('review', '--review', 'R1', '--kind', 'integrated', '--report',
                    str(old.relative_to(self.project)), ok=False)
        self.assertFalse((self.run / 'review-evidence').exists())
        self.assertEqual(before, (self.run / 'ledger.json').read_bytes())

    def test_private_evidence_and_minimal_check_record(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1', 'print("unnecessary raw output")')
        check = next(self.run.glob('check-*.txt'))
        self.assertNotIn('unnecessary', check.read_text())
        self.assertNotIn(sys.executable, check.read_text())
        self.ledger('dispatch', '--review', 'R1')
        report = self.report('review.md')
        (self.project / report).chmod(0o400)
        self.review('R1', 'integrated', report=report)
        archive = next((self.run / 'review-evidence').glob('*.md'))
        self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o400)
        for path in [self.run, self.run / 'review-evidence', self.run / 'snapshots/T1',
                     self.run / 'snapshots/T1/a.txt', self.run / 'ledger.json', check]:
            self.assertEqual(path.stat().st_mode & 0o077, 0, str(path))
        self.gate()

    def test_isolated_authorized_dirty_snapshot_preserves_prior_and_legacy_data(self):
        old = self.run.parent / 'old' / 'snapshots/base/private.txt'
        old.parent.mkdir(parents=True)
        legacy = self.project / 'docs/plans' / (PLAN_ID + '.md')
        private = self.project / 'private-note'
        for path in (old, legacy, private):
            path.write_text('not part of this run\n')
        (self.project / 'a.txt').write_text('authorized dirty source\n')
        self.init()
        baseline = self.run / 'snapshots/base'
        self.assertEqual((baseline / 'a.txt').read_text(), 'authorized dirty source\n')
        for path in (old, legacy, private):
            name = str(path.relative_to(self.project))
            self.assertFalse((baseline / name).exists())
            self.assertNotIn(name, (self.run / 'ledger.json').read_text())
            self.assertEqual(path.read_text(), 'not part of this run\n')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('authorized change\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate()
        (self.project / 'undeclared.txt').write_text('unreviewed edit')
        self.gate(ok=False)

    def test_unapproved_staged_change_blocks_even_with_unchanged_working_bytes(self):
        self.contract(paths=['a.txt'])
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('ok')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate()
        subprocess.run(['git', 'update-index', '--chmod=+x', 'b.txt'], cwd=self.project, check=True)
        self.gate(ok=False)

    def test_quick_commands_from_guide(self):
        guide = (SCRIPT.parent.parent / 'execute.md').read_text()
        example = guide.split('## Quick example', 1)[-1].split('## ', 1)[0]
        blocks = [part.split('```', 1)[0] for part in example.split('```sh\n')[1:]]
        self.assertEqual(len(blocks), 2)
        worker = """printf 'Welcome\\n' > a.txt
printf 'status: pass\\nwrite-scope: clean\\nConfirmed exact label.\\n' > "$RUN/T1.md"
"""
        result = subprocess.run(['sh', '-eu'], cwd=self.project, text=True,
                                input=blocks[0] + worker + blocks[1], capture_output=True,
                                env=dict(os.environ, PRO=str(SCRIPT.parent.parent), ID=PLAN_ID,
                                         SESSION='execute-1', RUN_ID=self.run_id))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"state": "delivered"', self.plan.read_text())

    def test_mixed_handoff_through_delivery_keeps_critique_separate(self):
        self.contract(paths=['a.txt'], artifacts=['$RUN/exports/offer.txt'], criteria=['AC1','AC2'], tasks={'T1':'high'})
        self.approval('check', 'execute-1')
        self.ledger('init', '--budget', '5', '--reserve', '3')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('offer\n')
        export = self.run / 'exports/offer.txt'
        export.write_text('490 THB\n')
        name = str(export.relative_to(self.project))
        self.accept('T1', ['a.txt', name], risk='high')
        self.ledger('dispatch', '--review', 'C1', '--final-review')
        self.review('C1', 'artifact', status='fail')
        self.ledger('dispatch', '--review', 'R1', '--final-review')
        self.review('R1', 'task', 'T1')
        self.review('R1', 'integrated')
        security = self.report('S1-security.md', 'status: pass\n')
        self.ledger('review', '--review', 'R1', '--kind', 'security', '--report', security, ok=False)
        self.ledger('dispatch', '--review', 'S1', '--final-review')
        self.review('S1', 'security')
        self.check('AC1', 'from pathlib import Path; assert Path("a.txt").read_text().strip() == "offer"')
        self.check('AC2', 'from pathlib import Path; assert Path(' + repr(name) +
                   ').read_text().strip() == "490 THB"')
        self.gate(ok=False)
        self.ledger('dispatch', '--review', 'C2', '--final-review')
        self.review('C2', 'artifact')
        self.gate()
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.approval('delivered', 'execute-1', '--run-id', self.run_id)
        self.assertIn('"state": "delivered"', self.plan.read_text())

    def test_non_git_export_only_requires_latest_independent_critique_and_snapshot(self):
        (self.project / '.git').rename(self.project / 'unused-git')
        self.contract(artifacts=['$RUN/exports/offer.txt'])
        self.init(budget=6, reserve=3)
        self.ledger('dispatch', '--task', 'T1')
        export = self.run / 'exports/offer.txt'
        export.write_text('490 THB\n')
        name = str(export.relative_to(self.project))
        self.accept('T1', [name])
        self.assertEqual((self.run / 'snapshots/T1' / name).read_bytes(), export.read_bytes())
        self.check('AC1', 'from pathlib import Path; assert Path(' + repr(name) +
                   ').read_text().strip() == "490 THB"')
        self.gate(ok=False)
        for idx, status in enumerate(('pass', 'unverified', 'fail', 'pass')):
            rid = 'C' + str(idx)
            self.ledger('dispatch', '--review', rid, '--final-review')
            self.review(rid, 'artifact', status=status)
            self.gate(ok=status == 'pass')
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.approval('delivered', 'execute-1', '--run-id', self.run_id)
        self.assertEqual((self.project / 'a.txt').read_text(), 'a0\n')

    def test_criterion_mapping_cannot_use_arbitrary_subset(self):
        self.ledger('init', '--criteria', 'AC7', '--budget', '1', '--reserve', '0', ok=False)
        self.assertFalse(self.run.exists())

    def test_dependent_sees_two_accepted_files_and_dirty_new_recover(self):
        self.contract(paths=['a.txt', 'b.txt', 'new.txt'], tasks={'T1': 'low', 'T2': 'low', 'T3': 'low'})
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('a1\n')
        self.accept('T1', ['a.txt'])
        self.ledger('dispatch', '--task', 'T2')
        (self.project / 'b.txt').write_text('b1\n')
        (self.project / 'new.txt').write_text('new\n')
        self.accept('T2', ['b.txt', 'new.txt'])
        self.ledger('dispatch', '--task', 'T3')
        self.ledger('verify')
        manifest = json.loads((self.run / 'ledger.json').read_text())
        self.assertEqual([t['task'] for t in manifest['tasks']], ['T1', 'T2'])
        self.assertEqual(manifest['dispatches'][-1]['base'], manifest['tasks'][-1]['candidate'])
        self.assertEqual((self.run / 'snapshots/T2/new.txt').read_text(), 'new\n')
        self.assertEqual((self.run / 'snapshots/T2/b.txt').read_text(), 'b1\n')
        self.assertEqual((self.project / 'a.txt').read_text(), 'a1\n')

    def test_same_diffstat_inversion_and_missing_file_invalidate_evidence(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('if allowed:\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        (self.project / 'a.txt').write_text('if denied:\n')
        self.gate(ok=False)
        self.ledger('verify', ok=False)
        (self.project / 'a.txt').write_text('if allowed:\n')
        (self.project / 'a.txt').unlink()
        self.gate(ok=False)

    def test_late_fix_invalidates_prior_check_and_unverified_criterion_blocks(self):
        self.contract(paths=['a.txt', 'b.txt'], criteria=['AC1', 'AC2'], tasks={'T1':'low','T2':'low'})
        self.init(criteria='AC1,AC2')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('fixed\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate(ok=False)
        self.ledger('dispatch', '--task', 'T2')
        (self.project / 'b.txt').write_text('late regression\n')
        self.accept('T2', ['b.txt'])
        self.gate(ok=False)
        self.check('AC2')
        self.gate(ok=False)  # AC1 was for the previous candidate.
        self.check('AC1')
        self.gate()

    def test_stale_ledger_blocks_rebind_and_preserves_dirty_work(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('uncommitted\n')
        self.accept('T1', ['a.txt'])
        (self.project / 'a.txt').write_text('later dirty work\n')
        self.ledger('rebind', '--previous-session', 'execute-1', ok=False, session='execute-2')
        self.assertEqual((self.project / 'a.txt').read_text(), 'later dirty work\n')
        (self.project / 'a.txt').write_text('uncommitted\n')
        self.ledger('rebind', '--previous-session', 'execute-1', session='execute-2')
        self.ledger('verify', session='execute-2')
        self.ledger('verify', ok=False, session='execute-1')

    def test_budget_safe_stop_and_review_gates(self):
        self.init(budget=3, reserve=2)
        self.ledger('dispatch', '--task', 'T1')
        self.ledger('dispatch', '--task', 'T2', ok=False)
        (self.project / 'a.txt').write_text('a1\n')
        self.accept('T1', ['a.txt'], risk='high')
        self.check('AC1')
        self.gate(ok=False)
        self.ledger('dispatch', '--task', 'extra', '--final-review', ok=False)
        self.ledger('dispatch', '--review', 'R1', '--final-review')
        self.review('R1', 'task', 'T1')
        self.review('R1', 'integrated')
        self.gate(ok=False)
        security = self.report('S1-security.md', 'status: pass\n')
        self.ledger('review', '--review', 'R1', '--kind', 'security', '--report', security, ok=False)
        self.ledger('dispatch', '--review', 'S1', '--final-review')
        self.review('S1', 'security')
        self.gate()
        self.ledger('dispatch', '--review', 'extra', '--final-review', ok=False)
        self.ledger('review', '--review', 'S1', '--kind', 'security', '--report', security, ok=False)
        saved = json.loads((self.run / 'ledger.json').read_text())
        self.assertEqual(len(saved['dispatches']), 3)
        self.assertEqual([r['review'] for r in saved['reviews']], ['R1', 'R1', 'S1'])

    def test_completion_uses_current_candidate_evidence(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        attempt = subprocess.run([sys.executable, str(APPROVAL), 'verified', str(self.plan), '--project',
                                  str(self.project), '--plan-id', PLAN_ID, '--session', 'execute-1',
                                  '--run-id', self.run_id], capture_output=True, text=True)
        self.assertEqual(attempt.returncode, 1)
        self.check('AC1')
        self.gate()
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.approval('delivered', 'execute-1', '--run-id', self.run_id)

    def test_verified_recovery_permits_only_delivery(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate()
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.ledger('verify')
        self.ledger('rebind', '--previous-session', 'execute-1', session='execute-2')
        self.ledger('dispatch', '--task', 'T1-fix1', session='execute-2', ok=False)
        self.approval('delivered', 'execute-2', '--run-id', self.run_id)

    def test_additional_review_failure_blocks_even_low_risk(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.ledger('dispatch', '--review', 'R1')
        self.review('R1', 'integrated', status='fail')
        self.gate(ok=False)

    def test_failed_check_is_retained_and_cannot_pass_gate(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c',
                    'raise SystemExit(7)', ok=False)
        self.gate(ok=False)
        failed = json.loads((self.run / 'ledger.json').read_text())['checks'][0]
        self.assertEqual(failed['exit_code'], 7)
        self.assertIn('exit: 7', (self.project / failed['report']).read_text())
        self.check('AC1')
        self.gate()
        self.assertIn('exit: 7', (self.project / failed['report']).read_text())

    def test_init_rejects_omitted_mapped_criterion(self):
        self.approval('revise', 'planning-1')
        self.plan.write_text(self.plan.read_text().replace(
            '<!-- mew-pro-records -->', '| AC2 | check two |\n<!-- mew-pro-records -->'))
        self.approval('ready', 'planning-1')
        self.approval('approve', 'planning-1', '--approval', 'Approve revision 2')
        self.ledger('init', '--criteria', 'AC1', '--budget', '4', '--reserve', '1', ok=False)
        self.assertFalse(self.run.exists())

    def test_later_failed_check_overrides_earlier_pass_until_resolved(self):
        self.contract(paths=['a.txt', 'b.txt'], criteria=['AC1', 'AC2'])
        self.init(criteria='AC1,AC2')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.check('AC2')
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c',
                    'raise SystemExit(7)', ok=False)
        self.gate(ok=False)
        self.check('AC1')
        self.gate()

    def test_mode_only_change_accepts_then_mode_loss_invalidates(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        path = self.project / 'a.txt'
        path.chmod(0o755)
        self.accept('T1', ['a.txt'])
        self.check('AC1', 'import os; assert os.access("a.txt", os.X_OK)')
        self.gate()
        path.chmod(0o644)
        self.gate(ok=False)

    def test_run_artifact_must_be_registered_and_bound(self):
        self.contract(paths=['a.txt'], artifacts=['$RUN/exports/final.txt'], tasks={'T1':'low','T2':'low'})
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.gate(ok=False)
        self.ledger('dispatch', '--task', 'T2')
        artifact = self.run / 'exports/final.txt'
        artifact.write_text('approved final copy\n')
        script = 'from pathlib import Path; assert Path(' + repr(str(artifact)) + ').read_text() == "approved final copy\\n"'
        self.gate(ok=False)
        self.accept('T2', [str(artifact.relative_to(self.project))])
        self.check('AC1', script)
        self.gate(ok=False)
        self.ledger('dispatch', '--review', 'C1', '--final-review')
        self.review('C1', 'artifact')
        self.gate()
        artifact.write_text('wrong copy\n')
        self.gate(ok=False)
        artifact.unlink()
        self.gate(ok=False)

    def test_check_cannot_modify_a_registered_artifact(self):
        self.contract(artifacts=['$RUN/exports/final.txt'])
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        artifact = self.run / 'exports/final.txt'
        artifact.write_text('approved\n')
        self.accept('T1', [str(artifact.relative_to(self.project))])
        script = 'from pathlib import Path; Path(' + repr(str(artifact)) + ').write_text("changed\\n")'
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c', script, ok=False)
        self.gate(ok=False)

    def test_later_failed_review_overrides_prior_pass(self):
        self.init(budget=5, reserve=4)
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        self.check('AC1')
        self.ledger('dispatch', '--review', 'R1', '--final-review')
        self.review('R1', 'task', 'T1')
        self.review('R1', 'integrated')
        self.gate()
        for rid, status in [('R2', 'fail'), ('R3', 'unverified'), ('R4', 'pass')]:
            self.ledger('dispatch', '--review', rid, '--final-review')
            self.review(rid, 'task', 'T1', status)
            self.gate(ok=status == 'pass')

    def test_corrected_review_can_reuse_report_path_without_losing_history(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        self.check('AC1')
        self.ledger('dispatch', '--review', 'R1')
        self.review('R1', 'integrated')
        report = self.report('review.md', 'status: fail\nUnresolved finding.\n')
        self.review('R1', 'task', 'T1', 'fail', report)
        self.gate(ok=False)
        self.ledger('dispatch', '--review', 'R2')
        self.report('review.md', 'status: pass\nFinding resolved.\n')
        self.review('R2', 'task', 'T1', report=report)
        self.gate()
        records = json.loads((self.run / 'ledger.json').read_text())['reviews']
        attempts = [item for item in records if item['kind'] == 'task']
        self.assertNotEqual(attempts[0]['archive'], attempts[1]['archive'])
        self.assertIn('status: fail', (self.project / attempts[0]['archive']).read_text())
        self.assertIn('status: pass', (self.project / attempts[1]['archive']).read_text())

    def test_archive_symlink_rejection_writes_nothing_outside_project(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        self.check('AC1')
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside).resolve()
            (self.run / 'review-evidence').symlink_to(target, target_is_directory=True)
            self.ledger('dispatch', '--review', 'R1')
            self.ledger('review', '--review', 'R1', '--kind', 'task', '--task', 'T1',
                        '--report', self.report('review.md'), ok=False)
            self.assertEqual(list(target.iterdir()), [])

    def test_snapshot_parent_symlink_rejection_writes_nothing_outside_project(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside).resolve()
            (self.run / 'snapshots').rename(self.run / 'old-snapshots')
            (self.run / 'snapshots').symlink_to(target, target_is_directory=True)
            self.ledger('accept', '--task', 'T1', '--risk', 'low',
                        '--report', self.report('T1.md'), '--paths', 'a.txt', ok=False)
            self.assertEqual(list(target.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
