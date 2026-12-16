"""Private installer checks in disposable homes only."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.pro.test_identity import discover, snapshot


REPO = Path(__file__).resolve().parents[2]
INSTALLER = REPO / 'install-pro.sh'
CLIENTS = ('codex', 'antigravity', 'grok', 'cursor', 'claude')
ROLES = ('worker', 'worker-heavy', 'worker-mech', 'reviewer', 'reviewer-heavy', 'critic')


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / 'home'
        self.home.mkdir()
        skills = self.home / '.agents/skills'
        agents = self.home / '.codex/agents'
        skills.mkdir(parents=True)
        agents.mkdir(parents=True)
        (skills / 'mew-kickoff').symlink_to(REPO / 'skills/mew-kickoff', target_is_directory=True)
        for source in (REPO / 'agents/codex').glob('*.toml'):
            (agents / source.name).symlink_to(source)
        (self.home / '.codex/config.toml').write_text('model = "fixture-default"\n')
        self.baseline = snapshot(self.home)

    def run_installer(self, *args, env=None, success=True):
        result = subprocess.run(['/bin/bash', str(INSTALLER), '--home', str(self.home), *args],
                                cwd=REPO, env=env, text=True, capture_output=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_first_repeat_remove_and_legacy_invariance(self):
        self.assertEqual(discover(self.home / '.agents/skills'),
                         {'$mew-kickoff': (REPO / 'skills/mew-kickoff').resolve()})
        self.run_installer('--clients', 'codex,antigravity')
        current = snapshot(self.home)
        self.assertEqual({key: current[key] for key in self.baseline}, self.baseline)
        self.assertEqual(discover(self.home / '.agents/skills')['$mew-kickoff-pro'],
                         (REPO / 'skills/mew-kickoff-pro').resolve())
        self.assertEqual(len(list((self.home / '.codex/agents').glob('mew-pro-*.toml'))), 6)
        self.assertEqual(len(list((self.home / '.gemini/config/agents').glob('mew-pro-*.md'))), 6)
        first = snapshot(self.home)
        self.run_installer('--clients', 'codex,antigravity')
        self.assertEqual(snapshot(self.home), first)
        self.run_installer('--clients', 'codex,antigravity', '--remove')
        self.assertEqual(snapshot(self.home), self.baseline)
        self.assertEqual(discover(self.home / '.agents/skills'),
                         {'$mew-kickoff': (REPO / 'skills/mew-kickoff').resolve()})

    def test_every_client_uses_unique_native_names(self):
        self.run_installer('--clients', ','.join(CLIENTS))
        for client, skill_dir, agents_dir, suffix in (
            ('codex', '.agents/skills', '.codex/agents', '.toml'),
            ('antigravity', '.gemini/config/skills', '.gemini/config/agents', '.md'),
            ('grok', '.grok/skills', '.grok/agents', '.md'),
            ('cursor', '.cursor/skills', '.cursor/agents', '.md'),
            ('claude', '.claude/skills', '.claude/agents', '.md'),
        ):
            with self.subTest(client=client):
                self.assertEqual((self.home / skill_dir / 'mew-kickoff-pro').resolve(),
                                 (REPO / 'skills/mew-kickoff-pro').resolve())
                self.assertEqual({p.name for p in (self.home / agents_dir).glob('mew-pro-*')},
                                 {'mew-pro-' + role + suffix for role in ROLES})
        self.run_installer('--clients', ','.join(CLIENTS), '--remove')
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_remove_selected_client_preserves_other_pro_client(self):
        self.run_installer('--clients', 'codex,antigravity')
        self.run_installer('--clients', 'codex', '--remove')
        self.assertFalse((self.home / '.agents/skills/mew-kickoff-pro').exists())
        self.assertTrue((self.home / '.gemini/config/skills/mew-kickoff-pro').is_symlink())
        self.assertEqual({key: snapshot(self.home)[key] for key in self.baseline}, self.baseline)
        self.run_installer('--clients', 'antigravity', '--remove')
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_removed_client_relinquishes_its_directories(self):
        self.run_installer('--clients', 'codex,antigravity')
        self.run_installer('--clients', 'antigravity', '--remove')
        retired = self.home / '.gemini/config/skills'
        self.assertFalse(retired.exists())
        retired.mkdir(parents=True)
        self.run_installer('--clients', 'codex', '--remove')
        self.assertTrue(retired.is_dir(), 'a new directory belongs to the user')
        self.assertFalse((self.home / '.mew-kickoff-pro-install.json').exists())

    def test_conflict_preflight_is_all_or_nothing(self):
        foreign = self.home / '.gemini/config/agents/mew-pro-worker.md'
        foreign.parent.mkdir(parents=True)
        foreign.write_text('foreign')
        before = snapshot(self.home)
        self.run_installer('--clients', 'codex,antigravity', success=False)
        self.assertEqual(snapshot(self.home), before)

    def test_foreign_parent_symlink_and_modified_owned_link_stop(self):
        outside = Path(self.temp.name) / 'outside'
        outside.mkdir()
        (self.home / '.gemini').symlink_to(outside, target_is_directory=True)
        before = snapshot(self.home)
        self.run_installer('--clients', 'antigravity', success=False)
        self.assertEqual(snapshot(self.home), before)
        (self.home / '.gemini').unlink()
        self.run_installer('--clients', 'codex')
        changed = self.home / '.codex/agents/mew-pro-worker.toml'
        changed.unlink()
        changed.symlink_to(self.home / '.codex/config.toml')
        before = snapshot(self.home)
        self.run_installer('--clients', 'codex', '--remove', success=False)
        self.assertEqual(snapshot(self.home), before)

    def test_update_retargets_owned_entries_only(self):
        self.run_installer('--clients', 'codex')
        old = (self.home / '.codex/agents/mew-pro-worker.toml').readlink()
        alternate = Path(self.temp.name) / 'alternate'
        shutil.copytree(REPO / 'skills/mew-kickoff-pro', alternate / 'skills/mew-kickoff-pro')
        shutil.copytree(REPO / 'agents/pro', alternate / 'agents/pro')
        self.run_installer('--clients', 'codex', '--repo', str(alternate))
        self.assertNotEqual((self.home / '.codex/agents/mew-pro-worker.toml').readlink(), old)
        self.assertEqual((self.home / '.codex/agents/mew-pro-worker.toml').resolve(),
                         (alternate / 'agents/pro/codex/mew-pro-worker.toml').resolve())
        self.assertEqual({key: snapshot(self.home)[key] for key in self.baseline}, self.baseline)
        self.run_installer('--clients', 'codex', '--remove')
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_source_parent_symlink_outside_checkout_is_rejected(self):
        alternate = Path(self.temp.name) / 'alternate'
        shutil.copytree(REPO / 'skills/mew-kickoff-pro', alternate / 'skills/mew-kickoff-pro')
        source_agents = alternate / 'agents/pro/codex'
        source_agents.parent.mkdir(parents=True)
        source_agents.symlink_to(REPO / 'agents/pro/codex', target_is_directory=True)
        self.run_installer('--clients', 'codex', '--repo', str(alternate), success=False)
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_midway_failure_rolls_back_new_and_updated_links(self):
        self.run_installer('--clients', 'codex')
        before = snapshot(self.home)
        alternate = Path(self.temp.name) / 'alternate'
        shutil.copytree(REPO / 'skills/mew-kickoff-pro', alternate / 'skills/mew-kickoff-pro')
        shutil.copytree(REPO / 'agents/pro', alternate / 'agents/pro')
        env = os.environ.copy()
        env['MEW_PRO_TEST_FAIL_AFTER'] = '3'
        self.run_installer('--clients', 'codex,antigravity', '--repo', str(alternate),
                           env=env, success=False)
        self.assertEqual(snapshot(self.home), before)

    def test_failed_owned_link_replacement_restores_and_allows_retry(self):
        self.run_installer('--clients', 'codex')
        before = snapshot(self.home)
        alternate = Path(self.temp.name) / 'alternate'
        shutil.copytree(REPO / 'skills/mew-kickoff-pro', alternate / 'skills/mew-kickoff-pro')
        shutil.copytree(REPO / 'agents/pro', alternate / 'agents/pro')
        spec = importlib.util.spec_from_file_location('install_pro', REPO / 'scripts/install_pro.py')
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        original = Path.symlink_to
        failed = False

        def fail_once(path, target, *args, **kwargs):
            nonlocal failed
            if path.name.startswith('mew-pro-worker.toml') and not failed:
                failed = True
                raise OSError('simulated single symlink creation failure')
            return original(path, target, *args, **kwargs)

        with mock.patch.object(Path, 'symlink_to', fail_once):
            with self.assertRaisesRegex(OSError, 'simulated single symlink creation failure'):
                installer.transact(self.home, alternate, ('codex',), False)
        self.assertTrue(failed)
        self.assertEqual(snapshot(self.home), before)
        self.run_installer('--clients', 'codex', '--repo', str(alternate))
        self.run_installer('--clients', 'codex', '--remove')
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_missing_required_dependency_fails_without_writes(self):
        env = os.environ.copy()
        env['PATH'] = '/nonexistent'
        self.run_installer('--clients', 'codex', env=env, success=False)
        self.assertEqual(snapshot(self.home), self.baseline)

    def test_explicit_client_selection_and_manifest_safety(self):
        self.run_installer('--clients', 'no-such-client', success=False)
        self.assertEqual(snapshot(self.home), self.baseline)
        marker = self.home / '.mew-kickoff-pro-install.json'
        marker.symlink_to(self.home / '.codex/config.toml')
        before = snapshot(self.home)
        self.run_installer('--clients', 'codex', success=False)
        self.assertEqual(snapshot(self.home), before)


if __name__ == '__main__':
    unittest.main()
