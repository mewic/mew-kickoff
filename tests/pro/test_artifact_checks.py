"""Run documented, bounded artifact recipes on synthetic exports and primary data.

These checks test the recipes, not browser rendering or autonomous critic behavior.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2] / 'skills/mew-kickoff-pro'


class ArtifactRecipeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)

    def recipe(self, guide, *args):
        text = (ROOT / 'checks' / guide).read_text()
        blocks = re.findall(r'```python\n(.*?)\n```', text, flags=re.S)
        self.assertEqual(len(blocks), 1, 'one bounded runnable recipe per fixture guide')
        return subprocess.run([sys.executable, '-c', blocks[0], *map(str, args)],
                              cwd=self.project, capture_output=True, text=True)

    def write_slide(self, price):
        slide = self.project / 'offer.html'
        slide.write_text('<!doctype html><html><body><section aria-label="Offer slide">'
                         '<h1>Mew Workshop</h1>'
                         f'<p>Price: {price} THB</p>'
                         '<p>Book now</p></section></body></html>')
        return slide

    def mandatory(self):
        path = self.project / 'mandatory.json'
        path.write_text(json.dumps(['Mew Workshop', 'Price: 490 THB', 'Book now']))
        return path

    def test_corrected_script_cannot_pass_stale_slide_then_revised_export_passes(self):
        slide = self.write_slide(990)
        (self.project / 'speaker-script.txt').write_text('Price: 490 THB\nBook now\n')
        required = self.mandatory()
        stale = self.recipe('marketing-slides.md', slide, required)
        self.assertEqual(stale.returncode, 1, stale.stdout + stale.stderr)
        self.assertIn('Price: 490 THB', stale.stdout)
        slide = self.write_slide(490)
        corrected = self.recipe('marketing-slides.md', slide, required)
        self.assertEqual(corrected.returncode, 0, corrected.stdout + corrected.stderr)
        self.assertIn(hashlib.sha256(slide.read_bytes()).hexdigest(), corrected.stdout)

    def test_inaccessible_local_artifact_link_cannot_pass(self):
        missing = self.project / 'unavailable.html'
        result = self.recipe('marketing-slides.md', missing, self.mandatory())
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('INCOMPLETE', result.stdout)

    def test_unsupported_numerical_claim_fails_then_primary_calculation_passes(self):
        source = self.project / 'primary.csv'
        source.write_text('conversions,visits\n10,100\n')
        claim = self.project / 'claim.json'
        claim.write_text(json.dumps({'conversion_percent': '40'}))
        result = self.recipe('research.md', source, claim)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('unsupported', result.stdout)
        claim.write_text(json.dumps({'conversion_percent': '10'}))
        result = self.recipe('research.md', source, claim)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(hashlib.sha256(source.read_bytes()).hexdigest(), result.stdout)
        self.assertIn(hashlib.sha256(claim.read_bytes()).hexdigest(), result.stdout)

    def test_missing_primary_evidence_and_zero_denominator_fail(self):
        source = self.project / 'primary.csv'
        claim = self.project / 'claim.json'
        claim.write_text(json.dumps({'conversion_percent': '10'}))
        missing = self.recipe('research.md', source, claim)
        self.assertEqual(missing.returncode, 1, missing.stdout + missing.stderr)
        self.assertIn('INCOMPLETE', missing.stdout)
        source.write_text('conversions,visits\n0,0\n')
        invalid = self.recipe('research.md', source, claim)
        self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)
        self.assertIn('INCOMPLETE', invalid.stdout)


class CheckGuidanceTests(unittest.TestCase):
    """Structure only: these assertions are not behavioral verification."""
    def test_guides_and_summary_are_reachable(self):
        index = (ROOT / 'checks/README.md').read_text()
        for guide in ('web-apps.md', 'automation.md', 'marketing-slides.md',
                      'research.md', 'business.md'):
            self.assertIn(guide, index)
            self.assertTrue((ROOT / 'checks' / guide).is_file())
        self.assertIn('checks/README.md', (ROOT / 'execute.md').read_text())
        self.assertIn('summary.md', (ROOT / 'execute.md').read_text())

    def test_summary_covers_all_end_states_and_unknown_usage(self):
        summary = (ROOT / 'summary.md').read_text()
        for term in ('delivered', 'verified', 'blocked', 'incomplete', 'deferred',
                     'cancelled', 'tasks', 'criteria', 'elapsed', 'fix', 'requested',
                     'observed', 'input', 'cache writes', 'cache reads', 'output',
                     'unknown', 'Next action', 'denominator'):
            self.assertIn(term, summary)


if __name__ == '__main__':
    unittest.main()
