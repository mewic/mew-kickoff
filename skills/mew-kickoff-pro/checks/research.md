# Research checks

For every material factual or numerical claim in the final deliverable, open the cited primary source and record the supporting passage/table, date, units, population and scope. A citation's existence does not establish support. Distinguish observed facts, derived calculations, assumptions and recommendations; check currentness, contradictory evidence and uncertainty. Secondary sources may orient the search but cannot silently substitute for required primary evidence. If no primary evidence exists, label the limit and revise or remove the claim; leave any binding evidence requirement incomplete.

Reproduce calculations from the cited values, including denominator, units, currency/date and rounding. Compare the result with the actual final claim, not an updated note beside an old report. Keep source snapshots/authorized references and the claim version with the evidence. Record unavailable sources and stop dependent conclusions that require them.

## Bounded runnable example: conversion claim

For a controlled research fixture, save this as a project-local script and run `python3 check_conversion.py primary.csv claim.json` via execution `check`. The primary CSV has one data row with `conversions,visits`; the claim JSON contains the final deliverable's exact `conversion_percent` as a decimal string. The criterion in this example requires an exact percentage with no rounding. For real research, first inspect source authority, period and population, and verify that the extracted claim matches the delivered artifact. This arithmetic check cannot establish those semantic facts or validate other kinds of claims.

```python
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import sys

try:
    source = Path(sys.argv[1]).read_bytes()
    artifact = Path(sys.argv[2]).read_bytes()
    rows = list(csv.DictReader(io.StringIO(source.decode())))
    if len(rows) != 1:
        raise ValueError('require one primary data row')
    conversions, visits = (Decimal(rows[0][key]) for key in ('conversions', 'visits'))
    claim = Decimal(json.loads(artifact)['conversion_percent'])
    if not all(value.is_finite() for value in (conversions, visits, claim)):
        raise ValueError('require finite values')
    if not 0 <= conversions <= visits or visits <= 0:
        raise ValueError('invalid conversion count or denominator')
    expected = conversions / visits * 100
    if claim != expected:
        print('FAIL unsupported numerical claim:', claim, 'primary calculation:', expected)
        raise SystemExit(1)
    print('PASS arithmetic only; source_sha256=' + hashlib.sha256(source).hexdigest()
          + ' claim_sha256=' + hashlib.sha256(artifact).hexdigest())
except (OSError, ValueError, KeyError, TypeError, InvalidOperation, IndexError) as error:
    print('INCOMPLETE numerical claim check:', error)
    raise SystemExit(1)
```
