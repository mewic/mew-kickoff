# Marketing and slides

Open the actual final export or exact accessible linked revision. Check all binding copy, brand assets/tone, price and currency, dates, offer conditions, CTA wording and destination against approved references. Test the destination read-only where authorized. Inspect every page/frame at delivery size for hierarchy, clipping, contrast, legibility and asset quality; inspect applicable mobile placements. Record page/frame and revision with each finding. Speaker notes, a corrected script, an editor preview or extracted text alone cannot prove the delivered visual layout.

A blocked link is incomplete, even when its title looks correct. Use an authorized local export or regain access; do not silently change the delivery format. Re-export after changes and check the export again. A new source file does not repair an old delivered slide.

## Bounded runnable example: HTML slide export copy

For a self-contained HTML slide export with each required phrase in a text node, save the following as a project-local check script and run `python3 check_copy.py offer.html mandatory.json` via the execution `check` command. `mandatory.json` is a nonempty list of complete, approved text runs, for example `["Mew Workshop", "Price: 490 THB", "Book now"]`. Keep it bound to the approved agreement. This reads the export itself and prints its SHA-256. It fails an inaccessible export and a stale price even if a nearby script was corrected. It is only a copy smoke check: hidden/clipped text, brand, links and visual layout still need actual rendering. For PDF, slides or images use the installed format reader and rendered pages; do not claim this HTML example supports those formats. Text split across nested elements requires a reader appropriate to that export; do not weaken expected copy to obtain a pass.

```python
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

class TextRuns(HTMLParser):
    def __init__(self):
        super().__init__()
        self.runs = set()
        self.ignored = 0
        self.has_html = False

    def handle_starttag(self, tag, attrs):
        self.has_html |= tag == 'html'
        if tag in ('script', 'style'):
            self.ignored += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.ignored:
            self.ignored -= 1

    def handle_data(self, text):
        if not self.ignored:
            self.runs.add(' '.join(text.split()))

try:
    artifact = Path(sys.argv[1]).read_bytes()
    required = json.loads(Path(sys.argv[2]).read_text())
    if not isinstance(required, list) or not required or any(
            not isinstance(value, str) or not value.strip() for value in required):
        raise ValueError('require a nonempty approved text list')
    parser = TextRuns()
    parser.feed(artifact.decode())
    parser.close()
    if not parser.has_html:
        raise ValueError('expected a self-contained HTML export')
    missing = [value for value in required if ' '.join(value.split()) not in parser.runs]
    if missing:
        print('FAIL missing approved export text:', missing)
        raise SystemExit(1)
    print('PASS export copy only; sha256=' + hashlib.sha256(artifact).hexdigest())
except (OSError, ValueError, IndexError) as error:
    print('INCOMPLETE export copy check:', error)
    raise SystemExit(1)
```
