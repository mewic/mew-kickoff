"""Local discovery/storage checks; these do not claim a live client ran a role."""
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
PRO = REPO / 'skills/mew-kickoff-pro'
LEGACY = REPO / 'skills/mew-kickoff'
ROLES = ('worker', 'worker-heavy', 'worker-mech', 'reviewer', 'reviewer-heavy', 'critic')


def snapshot(root):
    """Include directory names, link targets and bytes behind file/directory links."""
    result = {}
    for current, dirs, files in os.walk(root, followlinks=True):
        for name in dirs + files:
            path = Path(current) / name
            result[str(path.relative_to(root))] = (
                os.readlink(path) if path.is_symlink() else None,
                hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None,
            )
    return result


def discover(skills):
    """Fixture of exact native skill-name lookup, not a client implementation."""
    result = {}
    for root in skills.iterdir():
        name = next(line[6:] for line in (root / 'SKILL.md').read_text().splitlines()
                    if line.startswith('name: '))
        if '$' + name in result:
            raise ValueError('duplicate skill identity')
        result['$' + name] = root.resolve()
    return result


class IdentityTests(unittest.TestCase):
    def test_duplicate_discovery_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            skills = Path(temp)
            for folder in ('one', 'two'):
                path = skills / folder
                path.mkdir()
                (path / 'SKILL.md').write_text('---\nname: duplicate\n---\n')
            with self.assertRaisesRegex(ValueError, 'duplicate skill identity'):
                discover(skills)

    def test_explicit_discovery_and_distinct_role_contracts(self):
        self.assertTrue(PRO.is_dir(), 'Pro sibling skill is missing')
        skill = (PRO / 'SKILL.md').read_text()
        self.assertIn('\nname: mew-kickoff-pro\n', skill)
        self.assertIn('\ndisable-model-invocation: true\n', skill)
        self.assertIn('allow_implicit_invocation: false', (PRO / 'agents/openai.yaml').read_text())
        contracts = list((PRO / 'roles').glob('mew-pro-*.md'))
        self.assertEqual({p.stem for p in contracts}, {'mew-pro-' + role for role in ROLES})
        legacy_names = {p.stem for p in (REPO / 'agents/codex').glob('*.toml')}
        for path in contracts:
            self.assertNotIn(path.stem, legacy_names)
            self.assertIn('name: ' + path.stem + '\n', path.read_text())

    def test_disposable_home_coexistence_and_removal_preserve_legacy(self):
        self.assertTrue(PRO.is_dir(), 'Pro sibling skill is missing')
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            skills = home / '.agents/skills'
            agents = home / '.codex/agents'
            skills.mkdir(parents=True)
            agents.mkdir(parents=True)
            (skills / 'mew-kickoff').symlink_to(LEGACY, target_is_directory=True)
            for source in (REPO / 'agents/codex').glob('*.toml'):
                (agents / source.name).symlink_to(source)
            (home / '.codex/config.toml').write_text('# pre-existing user defaults\n')
            baseline = snapshot(home)
            self.assertEqual(discover(skills), {'$mew-kickoff': LEGACY.resolve()})
            pro_link = skills / 'mew-kickoff-pro'
            pro_link.symlink_to(PRO, target_is_directory=True)
            routes = discover(skills)
            self.assertEqual(routes['$mew-kickoff'], LEGACY.resolve())
            self.assertEqual(routes['$mew-kickoff-pro'], PRO.resolve())
            for similar in ('$mew', '$mew-kickoff-p', '$mew-kickoff-pro-extra'):
                self.assertNotIn(similar, routes)
            current = snapshot(home)
            self.assertEqual({key: current[key] for key in baseline}, baseline)
            pro_link.unlink()
            self.assertEqual(snapshot(home), baseline)
            self.assertEqual(discover(skills), {'$mew-kickoff': LEGACY.resolve()})

    def test_plan_reservation_is_separate_and_never_overwrites(self):
        source = PRO / 'scripts/paths.py'
        self.assertTrue(source.is_file(), 'Pro plan reservation helper is missing')
        spec = importlib.util.spec_from_file_location('pro_paths', source)
        paths = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(paths)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp).resolve()
            legacy = project / 'docs/plans/2026-12-15-same-title.md'
            legacy.parent.mkdir(parents=True)
            legacy.write_text('legacy plan: preserve me')
            first = paths.reserve_plan(project, '2026-12-15-same-title')
            first.write_text('first Pro plan: preserve me')
            second = paths.reserve_plan(project, '2026-12-15-same-title')
            self.assertEqual(first.relative_to(project).as_posix(),
                             'docs/plans/mew-kickoff-pro/2026-12-15-same-title.md')
            self.assertEqual(second.stem, '2026-12-15-same-title-2')
            self.assertEqual(first.read_text(), 'first Pro plan: preserve me')
            self.assertEqual(legacy.read_text(), 'legacy plan: preserve me')
            self.assertEqual(second.read_text(), '')
            for invalid in ('../escape', '/tmp/escape', '2026-12-15-a/b', '2026-99-99-title'):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    paths.reserve_plan(project, invalid)
            outside = project / 'outside'
            outside.mkdir()
            other = project / 'other-project'
            other.mkdir()
            (other / 'docs').symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                paths.reserve_plan(other, '2026-12-15-same-title')
            self.assertEqual(list(outside.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
