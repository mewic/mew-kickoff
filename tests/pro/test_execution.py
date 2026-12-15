"""Scoped execution-ledger behavior in a disposable project."""
import json
import contextlib
import io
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
        self.plan.write_text(document())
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

    def report(self, name, contents='status: pass\nReviewed file content and checks.\n'):
        path = self.run / name
        path.write_text(contents)
        return str(path.relative_to(self.project))

    def accept(self, task, paths, risk='low'):
        report = self.report(task + '.md')
        self.ledger('accept', '--task', task, '--risk', risk, '--report', report,
                    '--paths', *paths)

    def check(self, criterion, script='print("ok")'):
        self.ledger('check', '--criterion', criterion, '--', sys.executable, '-c', script)

    def test_dependent_sees_two_accepted_files_and_dirty_new_recover(self):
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
        self.ledger('gate', ok=False)
        self.ledger('verify', ok=False)
        (self.project / 'a.txt').write_text('if allowed:\n')
        (self.project / 'a.txt').unlink()
        self.ledger('gate', ok=False)

    def test_late_fix_invalidates_prior_check_and_unverified_criterion_blocks(self):
        self.init(criteria='AC1,AC2')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('fixed\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.ledger('gate', ok=False)
        self.ledger('dispatch', '--task', 'T2')
        (self.project / 'b.txt').write_text('late regression\n')
        self.accept('T2', ['b.txt'])
        self.ledger('gate', ok=False)
        self.check('AC2')
        self.ledger('gate', ok=False)  # AC1 was for the previous candidate.
        self.check('AC1')
        self.ledger('gate')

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
        self.init(budget=2, reserve=1)
        self.ledger('dispatch', '--task', 'T1')
        self.ledger('dispatch', '--task', 'T2', ok=False)
        (self.project / 'a.txt').write_text('a1\n')
        self.accept('T1', ['a.txt'], risk='high')
        self.check('AC1')
        self.ledger('gate', ok=False)
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', self.report('review-task.md'))
        self.ledger('review', '--kind', 'integrated', '--report', self.report('review-integrated.md'))
        self.ledger('gate', ok=False)
        self.ledger('review', '--kind', 'security', '--report', self.report('review-security.md'))
        self.ledger('gate')
        self.ledger('dispatch', '--task', 'final-review', '--final-review')
        self.ledger('dispatch', '--task', 'extra', '--final-review', ok=False)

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
        self.ledger('gate')
        self.approval('verified', 'execute-1', '--run-id', self.run_id)
        self.approval('delivered', 'execute-1', '--run-id', self.run_id)

    def test_failed_check_is_retained_and_cannot_pass_gate(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c',
                    'raise SystemExit(7)', ok=False)
        self.ledger('gate', ok=False)
        failed = json.loads((self.run / 'ledger.json').read_text())['checks'][0]
        self.assertEqual(failed['exit_code'], 7)
        self.assertIn('exit: 7', (self.project / failed['report']).read_text())
        self.check('AC1')
        self.ledger('gate')
        self.assertIn('exit: 7', (self.project / failed['report']).read_text())

    def test_init_rejects_omitted_mapped_criterion(self):
        self.approval('revise', 'planning-1')
        self.plan.write_text(self.plan.read_text().replace(
            '<!-- mew-pro-records -->', '| AC1 | check one |\n| AC2 | check two |\n<!-- mew-pro-records -->'))
        self.approval('ready', 'planning-1')
        self.approval('approve', 'planning-1', '--approval', 'Approve revision 2')
        self.ledger('init', '--criteria', 'AC1', '--budget', '4', '--reserve', '1', ok=False)
        self.assertFalse(self.run.exists())

    def test_later_failed_check_overrides_earlier_pass_until_resolved(self):
        self.init(criteria='AC1,AC2')
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        self.check('AC1')
        self.check('AC2')
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c',
                    'raise SystemExit(7)', ok=False)
        self.ledger('gate', ok=False)
        self.check('AC1')
        self.ledger('gate')

    def test_mode_only_change_accepts_then_mode_loss_invalidates(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        path = self.project / 'a.txt'
        path.chmod(0o755)
        self.accept('T1', ['a.txt'])
        self.check('AC1', 'import os; assert os.access("a.txt", os.X_OK)')
        self.ledger('gate')
        path.chmod(0o644)
        self.ledger('gate', ok=False)

    def test_run_artifact_must_be_registered_and_bound(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        artifact = self.run / 'final-artifact.txt'
        artifact.write_text('approved final copy\n')
        script = 'from pathlib import Path; assert Path(' + repr(str(artifact)) + ').read_text() == "approved final copy\\n"'
        self.check('AC1', script)
        self.ledger('gate', ok=False)
        self.ledger('artifact', '--artifact', str(artifact.relative_to(self.project)))
        self.check('AC1', script)
        self.ledger('gate')
        artifact.write_text('wrong copy\n')
        self.ledger('gate', ok=False)
        artifact.unlink()
        self.ledger('gate', ok=False)

    def test_check_cannot_modify_a_registered_artifact(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'])
        artifact = self.run / 'final-artifact.txt'
        artifact.write_text('approved\n')
        self.ledger('artifact', '--artifact', str(artifact.relative_to(self.project)))
        script = 'from pathlib import Path; Path(' + repr(str(artifact)) + ').write_text("changed\\n")'
        self.ledger('check', '--criterion', 'AC1', '--', sys.executable, '-c', script, ok=False)
        self.ledger('gate', ok=False)

    def test_later_failed_review_overrides_prior_pass(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        self.check('AC1')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', self.report('review-1.md'))
        self.ledger('review', '--kind', 'integrated', '--report', self.report('integrated.md'))
        self.ledger('gate')
        failed = self.report('review-2.md', 'status: fail\nUnresolved finding.\n')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', failed, ok=False)
        self.ledger('gate', ok=False)
        unverified = self.report('review-unverified.md', 'status: unverified\nRuntime unavailable.\n')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', unverified, ok=False)
        self.ledger('gate', ok=False)
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', self.report('review-3.md'))
        self.ledger('gate')

    def test_corrected_review_can_reuse_report_path_without_losing_history(self):
        self.init()
        self.ledger('dispatch', '--task', 'T1')
        (self.project / 'a.txt').write_text('done\n')
        self.accept('T1', ['a.txt'], risk='medium')
        self.check('AC1')
        self.ledger('review', '--kind', 'integrated', '--report', self.report('integrated.md'))
        report = self.report('review.md', 'status: fail\nUnresolved finding.\n')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', report, ok=False)
        self.ledger('gate', ok=False)
        self.report('review.md', 'status: pass\nFinding resolved.\n')
        self.ledger('review', '--kind', 'task', '--task', 'T1', '--report', report)
        self.ledger('gate')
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
            self.ledger('review', '--kind', 'task', '--task', 'T1',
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
