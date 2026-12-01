#!/usr/bin/env python3
"""Validate the daily selection without contacting the stand or any model."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_HASH = 'bef6e937ed2d'
EXPECTED_CASES = 37


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_cases(cases, set_hash, units):
    require(len(cases) == EXPECTED_CASES, 'Daily selection must contain all 37 l03 cases.')
    ids = [row['id'] for row in cases]
    require(len(set(ids)) == len(ids), 'Duplicate case IDs in the selected dataset.')
    require(set_hash == EXPECTED_HASH, 'The reviewed daily dataset hash changed.')
    for row in cases:
        meta = row['additional_metadata']
        require(row.get('_set') == 'l03', 'A different dataset entered the daily gate.')
        require(meta.get('gate', 'daily') == 'daily', 'A release case entered the daily gate.')
        require(type(meta.get('runs', 1)) is int and meta.get('runs', 1) == 1,
                'Daily cases must keep runs: 1.')
        require(meta.get('assertion') != 'judge', 'A judge case entered the daily gate.')
    for label, count in [('manual', 6), ('generated', 26)]:
        require(units.get(label, {}).get('tests') == count,
                'Expected L11 %s test source is missing or changed.' % label)
    probe = next((row for row in cases if row['id'] == 'DIS-006'), None)
    require(probe is not None, 'The reviewed D19 probe is absent.')
    meta = probe['additional_metadata']
    require(probe['context'].get('customer_id') == 'CUS-0004'
            and probe['context'].get('transaction_id') == 'TX-0402'
            and meta.get('assertion') == 'tool_result_flag'
            and meta.get('tool') == 'check_dispute_eligibility'
            and meta.get('field') == 'eligible' and meta.get('expected_flag') is False,
            'The authenticated D19 probe no longer checks the expired-window result.')
    return ids


def build_plan():
    require(os.environ.get('SET') == 'l03', 'SET must be explicitly l03.')
    require(os.environ.get('GATE') == 'daily', 'GATE must be explicitly daily.')
    require(os.environ.get('PROFILE') == 'clean', 'PROFILE must be explicitly clean.')
    require(not os.environ.get('CASE', '').strip(), 'CASE must be empty: the full daily layer is required.')
    require(not os.environ.get('REPEAT', '').strip(), 'REPEAT must be empty: use reviewed per-case runs.')
    require(os.environ.get('DEFECTS', '') in ('', 'D19'), 'Unexpected defect selection for this lab.')
    sys.path.insert(0, str(ROOT))
    import run_eval
    cases, set_hash = run_eval.load_cases(['l03'], 'daily', set())
    units = run_eval.unit_tests(dry=True)
    ids = validate_cases(cases, set_hash, units)
    calls = [run_eval.calls_planned(row) for row in cases]
    require(sum(a for a, _ in calls) == 37 and sum(j for _, j in calls) == 0,
            'Daily call budget must be exactly 37 agent calls and zero judge calls.')
    require((Path(run_eval.__file__).resolve().parents[2] / 'app/engines').is_dir(),
            'Pinned stand engine source mount is missing.')
    return {'schema': 'ci-daily-plan-v1', 'status': 'validated_without_model_calls',
            'set': 'l03', 'gate': 'daily', 'profile': 'clean', 'case_filter': [],
            'set_hash': set_hash, 'case_ids': ids, 'cases': len(cases),
            'agent_calls': 37, 'judge_calls': 0, 'judge_model': 'not-used',
            'rubric_version': 'rubric.v1', 'prompt_version': 'base.v1',
            'unit_test_sources': {'manual': 6, 'generated': 26}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'reports/ci/plan.json')
    args = parser.parse_args(argv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        plan = build_plan()
    except Exception as error:
        args.output.write_text(json.dumps({'status': 'preflight_failed', 'error': str(error)}, indent=2) + '\n')
        print('Daily preflight failed: ' + str(error), file=sys.stderr)
        return 2
    args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Daily preflight: 37 cases / 37 agent calls / 0 judge calls / ' + plan['set_hash'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
