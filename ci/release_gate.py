#!/usr/bin/env python3
"""Check saved local release evidence without running a judge or authorizing deploy.

This is an offline check of an actual native run, not an Ollama run in hosted CI.
L10 did not approve qwen2.5:7b as an autonomous release authority.
"""
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'reports/release/ci-gate-20261201T142937Z-1796b7/release.json'
EXPECTED_IDS = ('HUM-001', 'HUM-002', 'HUM-003', 'HUM-004', 'HUM-005', 'MEM-001')
JUDGE_IDS = set(EXPECTED_IDS[:-1])
JUDGE_MODEL = 'qwen2.5:7b'
LOCAL_ENDPOINT = 'http://host.docker.internal:11434'
PINS = {
    'eval_commit': 'bdc28e23a85f086f604ae78e45892ab46c014adb',
    'stand_commit': '74f1995ca8e8e64e4526e374535c2c4e71a2bde1',
    'l11_commit': 'f5ef08fa215d369603116328000729d10cebba82',
    'judge_digest': '845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e',
    'archive_sha256': '4ff6171ecc887875fcb58ebd917cab78c2bbfc12274a50e156b64aa84d88ede7',
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def count(value, expected, message):
    require(type(value) is int and value == expected, message)


def timestamp(value):
    require(isinstance(value, str), 'Local observer timestamp is missing.')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'Local observer timestamp must include its timezone.')
    return parsed


def validate_evidence(record, observation, provenance, report_bytes, observation_bytes):
    require(isinstance(provenance, dict) and provenance.get('schema') == 'ci-local-release-provenance-v1',
            'Local release provenance schema is missing or different.')
    require(provenance.get('raw_report_sha256') == hashlib.sha256(report_bytes).hexdigest(),
            'Saved release report SHA-256 differs from native provenance.')
    require(provenance.get('observer_sha256') == hashlib.sha256(observation_bytes).hexdigest(),
            'Saved local observer SHA-256 differs from native provenance.')
    require(all(provenance.get(key) == value for key, value in PINS.items()),
            'Source, judge or native-archive identity differs from the measured release run.')
    require(provenance.get('backend') == 'ollama' and provenance.get('judge_model') == JUDGE_MODEL,
            'Provenance does not identify the expected local judge.')
    require(provenance.get('original_preserved') is True and provenance.get('sources_preserved') is True,
            'Native source or original stand preservation was not confirmed.')
    require(provenance.get('automatic_release_authorized') is False,
            'Provenance cannot override the recorded L10 release trust decision.')

    require(isinstance(record, dict), 'Saved release report is not a JSON object.')
    conditions = {'prompt_version': 'base.v1', 'set_hash': '8cddab59b23b', 'profile': 'clean',
                  'rubric_version': 'rubric.v1', 'judge_model': JUDGE_MODEL,
                  'set': 'l03', 'gate': 'release', 'case_filter': []}
    require(all(record.get(key) == value for key, value in conditions.items()),
            'Saved release report conditions differ from the measured local run.')
    count(record.get('total'), 6, 'Saved release report must contain six cases.')
    count(record.get('skipped'), 0, 'Skipped release cases cannot satisfy this evidence check.')
    rows = record.get('cases')
    require(isinstance(rows, list) and len(rows) == 6 and all(isinstance(row, dict) for row in rows),
            'Saved release case list is incomplete.')
    ids = [row.get('id') for row in rows]
    require(len(set(ids)) == 6 and set(ids) == set(EXPECTED_IDS), 'Saved release case IDs differ.')
    for row in rows:
        expected_assertion = 'judge' if row['id'] in JUDGE_IDS else 'numeric'
        require(type(row.get('passed')) is bool and row.get('skipped') is False
                and row.get('gate') == 'release' and row.get('set') == 'l03'
                and row.get('assertion') == expected_assertion,
                'Saved release verdict is skipped, incomplete or has a different assertion.')
    passed = sum(row['passed'] is True for row in rows)
    failed = 6 - passed
    count(record.get('passed'), passed, 'Release pass total disagrees with the stored cases.')
    count(record.get('failed'), failed, 'Release failure total disagrees with the stored cases.')
    count(record.get('exit_code'), 1 if failed else 0, 'Release exit code disagrees with its stored cases.')
    require(isinstance(record.get('machine'), dict), 'Release machine-call metadata is missing.')
    count(record['machine'].get('agent_calls'), 40, 'Release must retain its forty measured agent calls.')
    elapsed = record.get('elapsed')
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0,
            'Saved release elapsed is invalid.')
    units = record.get('unit_tests', {})
    require(isinstance(units, dict), 'Release unit-test metadata is missing.')
    for name, expected in [('manual', 6), ('generated', 26)]:
        unit = units.get(name, {})
        require(isinstance(unit, dict), 'Release unit-test result is invalid.')
        count(unit.get('exit_code'), 0, 'Pinned L11 unit tests did not pass.')
        count(unit.get('passed'), expected, 'Pinned L11 unit-test count differs.')
        count(unit.get('failed'), 0, 'Pinned L11 unit tests contain a failure.')

    require(isinstance(observation, dict) and observation.get('schema') == 'ci-local-judge-observer-v1',
            'Saved local judge observation schema differs.')
    require(observation.get('backend') == 'ollama' and observation.get('endpoint') == LOCAL_ENDPOINT
            and observation.get('expected_model') == JUDGE_MODEL,
            'Saved judge observation does not identify the local endpoint and model.')
    start, finish = timestamp(observation.get('started_utc')), timestamp(observation.get('finished_utc'))
    require(finish >= start, 'Saved local observer timestamps are inconsistent.')
    for name in ['ollama_calls_started', 'ollama_calls_succeeded']:
        count(observation.get(name), 5, 'Expected exactly five observed local judge backend calls.')
    for name in ['ollama_calls_failed', 'blocked_cloud_calls', 'policy_rejections']:
        count(observation.get(name), 0, 'Saved judge observation contains a failure or cloud/policy attempt.')
    require(observation.get('capture_errors') == [], 'Local judge observation was not captured completely.')
    events = observation.get('events')
    require(isinstance(events, list) and len(events) == 5
            and all(isinstance(event, dict) for event in events), 'Local judge event list is incomplete.')
    require({event.get('case_id') for event in events} == JUDGE_IDS,
            'Observed judge calls do not cover the five HUM cases exactly once.')
    for event in events:
        require(event.get('backend') == 'ollama' and event.get('model') == JUDGE_MODEL
                and event.get('endpoint') == LOCAL_ENDPOINT and event.get('status') == 'completed',
                'A saved judge event used a different backend/model or did not complete.')
        event_start, event_finish = timestamp(event.get('started_utc')), timestamp(event.get('finished_utc'))
        require(start <= event_start <= event_finish <= finish, 'A saved judge event falls outside its observed run.')
    return {'passed': passed, 'failed': failed, 'total': 6,
            'failing_cases': [{'id': row['id'], 'detail': row.get('detail', '')}
                              for row in rows if row['passed'] is False],
            'actual_local_judge_calls': 5, 'automatic_release_authorized': False}


def main():
    try:
        report_bytes = REFERENCE.read_bytes()
        observation_bytes = (REFERENCE.parent / 'observation.json').read_bytes()
        provenance = json.loads((REFERENCE.parent / 'provenance.json').read_text(encoding='utf-8'))
        result = validate_evidence(json.loads(report_bytes), json.loads(observation_bytes), provenance,
                                   report_bytes, observation_bytes)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print('Release blocked: saved local evidence is missing or invalid: ' + str(error), file=sys.stderr)
        return 1
    print('Saved native release evidence verified; no agent or judge was called by this CI check.')
    print('Local Ollama %s: %d/%d passed; %d actual local judge backend calls.' %
          (JUDGE_MODEL, result['passed'], result['total'], result['actual_local_judge_calls']))
    for row in result['failing_cases']:
        print('Stored failure %s: %s' % (row['id'], row['detail']))
    if result['failed']:
        print('Release blocked: the saved local release report is red.', file=sys.stderr)
    else:
        print('Release blocked: a green saved report is not autonomous deployment authorization under the L10 decision.',
              file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
