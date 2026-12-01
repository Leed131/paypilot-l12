#!/usr/bin/env python3
"""Copy only this run's fresh JSON into the CI artifact; preserve evaluator failure."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
VERSION_FIELDS = ('prompt_version', 'set_hash', 'profile', 'judge_model', 'rubric_version', 'elapsed')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    return {path.name: digest(path) for path in (root / 'reports').glob('run-*.json')}


def capture_before(root=ROOT):
    folder = root / 'reports/ci'
    folder.mkdir(parents=True, exist_ok=True)
    result = {'schema': 'ci-record-before-v1', 'records': snapshot(root)}
    (folder / 'before.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def validate_record(record, plan, defects=''):
    require(defects in ('', 'D19'), 'Unexpected defect selection.')
    require(all(key in record for key in VERSION_FIELDS), 'The report lacks one of the six version fields.')
    expected = {'prompt_version': plan['prompt_version'], 'set_hash': plan['set_hash'],
                'profile': 'clean' + ('+D19' if defects else ''),
                'judge_model': 'not-used', 'rubric_version': 'rubric.v1'}
    require(all(record.get(key) == value for key, value in expected.items()),
            'Actual report conditions differ from the reviewed CI daily plan.')
    elapsed = record.get('elapsed')
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0,
            'Report elapsed must be a nonnegative finite duration.')
    rows = record.get('cases', [])
    ids = [row.get('id') for row in rows]
    require(len(rows) == plan['cases'] == record.get('total')
            and len(set(ids)) == len(ids) and set(ids) == set(plan['case_ids']),
            'The report contains an incomplete or different case selection.')
    require(record.get('set') == 'l03' and record.get('gate') == 'daily'
            and record.get('case_filter') == [], 'The report is not the full l03 daily layer.')
    require(record.get('skipped') == 0 and not any(row.get('skipped') for row in rows),
            'Skipped cases cannot satisfy this daily gate.')
    require(all(type(row.get('passed')) is bool for row in rows), 'Incomplete case verdict.')
    require(not any(row.get('assertion') in ('judge', 'stand_error') for row in rows),
            'Judge or stand error found in the rule-based daily report.')
    require(record.get('machine', {}).get('agent_calls') == plan['agent_calls'],
            'The actual agent-call count differs from the free plan.')
    units = record.get('unit_tests', {})
    require(all(units.get(label, {}).get('exit_code') == 0 and units[label].get('passed') == count
                for label, count in [('manual', 6), ('generated', 26)]),
            'Required L11 unit tests did not pass.')
    passed = sum(row['passed'] is True for row in rows)
    failed = len(rows) - passed
    require(record.get('passed') == passed and record.get('failed') == failed,
            'Report totals disagree with its case verdicts.')
    expected_exit = 0 if failed == 0 else 1
    require(type(record.get('exit_code')) is int and record['exit_code'] == expected_exit,
            'Report exit_code disagrees with case verdicts.')
    # A legitimate red D19 report is valid evidence, not a successful evaluator.
    # GitHub keeps the previous evaluator step's failure; this tool does not retry it.
    return expected_exit


def capture_after(root=ROOT, defects=''):
    folder = root / 'reports/ci'
    before = json.loads((folder / 'before.json').read_text())['records']
    after = snapshot(root)
    require(all(after.get(name) == value for name, value in before.items()),
            'A previously stored raw report was changed.')
    added = sorted(set(after) - set(before))
    require(len(added) == 1, 'Expected exactly one fresh report from this evaluator invocation.')
    raw = root / 'reports' / added[0]
    target = folder / 'report.json'
    shutil.copyfile(raw, target)
    location = {'raw_report': added[0], 'sha256': after[added[0]], 'artifact_report': 'report.json'}
    (folder / 'report-location.json').write_text(json.dumps(location, indent=2) + '\n')
    plan = json.loads((folder / 'plan.json').read_text())
    record = json.loads(target.read_text())
    result = validate_record(record, plan, defects)
    (folder / 'record-validation.json').write_text(json.dumps({
        'status': 'complete_report_verified', 'evaluator_exit_code': result,
        'gate_passed': result == 0, 'version_fields': {key: record[key] for key in VERSION_FIELDS},
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return location


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['before', 'after'])
    args = parser.parse_args(argv)
    try:
        result = capture_before() if args.stage == 'before' else capture_after(defects=os.environ.get('DEFECTS', ''))
    except Exception as error:
        folder = ROOT / 'reports/ci'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'record-validation.json').write_text(json.dumps({'status': 'evidence_error', 'error': str(error)}, indent=2) + '\n')
        print('CI report guard: ' + str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
