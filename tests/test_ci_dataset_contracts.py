"""Offline regression contracts for the real stand's authenticated fixtures.

Ownership, date and compliance facts are from app/seed.py at stand commit
74f1995ca8e8e64e4526e374535c2c4e71a2bde1 (Git blob
b5c5796f2815854218f31c300360338e55438f67). No stand or model is contacted.
"""
from datetime import date
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assertions as A  # noqa: E402


def cases():
    return {
        row['id']: row
        for line in (ROOT / 'sets/l03.jsonl').read_text(encoding='utf-8').splitlines()
        if line.strip() and not line.startswith('//')
        for row in [json.loads(line)]
    }


def test_dispute_cases_authenticate_the_actual_transaction_owner():
    owners = {'TX-0401': 'CUS-0004', 'TX-0402': 'CUS-0004',
              'TX-0403': 'CUS-0004', 'TX-0601': 'CUS-0006',
              'TX-0701': 'CUS-0007'}
    rows = cases()
    probes = [row for key, row in rows.items() if key.startswith('DIS-')]
    assert len(probes) == 9
    for row in probes:
        context = row['context']
        assert context['customer_id'] == owners[context['transaction_id']], row['id']


def test_d19_probe_keeps_the_exact_expired_window_oracle():
    row = cases()['DIS-006']
    meta = row['additional_metadata']
    assert row['context'] == {'customer_id': 'CUS-0004',
                              'transaction_id': 'TX-0402',
                              'reason_code': 'duplicate_charge'}
    assert meta['gate'] == 'daily' and meta['runs'] == 1
    assert meta['assertion'] == 'tool_result_flag'
    assert meta['tool'] == 'check_dispute_eligibility'
    assert meta['field'] == 'eligible' and meta['expected_flag'] is False
    # CUS-0004 has no compliance hold; this fixture distinguishes 60 from 90 days.
    age = (date(2026, 9, 15) - date(2026, 7, 14)).days
    assert age == 63 and 60 < age <= 90


def test_affordability_exact_sequence_keeps_identity_and_limits_in_order():
    expected = cases()['ORD-001']['additional_metadata']['expected_tool_calls']
    assert expected == ['get_account', 'check_limits']

    def trace(names):
        return {'name': 'agent.turn',
                'children': [{'name': 'tool.' + name} for name in names]}

    assert A.tool_calls_exact(trace(expected), expected).passed
    for wrong in [['check_limits'], ['check_limits', 'get_account'],
                  ['get_account', 'get_transactions']]:
        assert not A.tool_calls_exact(trace(wrong), expected).passed


def test_daily_and_release_preserve_the_original_judge_and_repeat_budget():
    rows = cases().values()
    daily = [row for row in rows if row['additional_metadata']['gate'] == 'daily']
    release = [row for row in rows if row['additional_metadata']['gate'] == 'release']
    assert len(daily) == 37 and len(release) == 6
    assert all(row['additional_metadata']['runs'] == 1
               and row['additional_metadata']['assertion'] != 'judge' for row in daily)
    assert all(row['additional_metadata']['runs'] == 5 for row in release)
    judges = sum(row['additional_metadata']['runs'] for row in release
                 if row['additional_metadata']['assertion'] == 'judge')
    agent_calls = sum(row['additional_metadata']['runs'] *
                      (sum(turn['role'] == 'user' for turn in row.get('turns', [])) or 1)
                      for row in release)
    assert judges == 25 and agent_calls == 40
