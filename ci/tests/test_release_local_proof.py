"""Offline evidence-integrity tests. No model or stand is contacted."""
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout, redirect_stderr

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('release_local_proof', ROOT / 'ci/release_gate.py')
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
PROOF = ROOT / 'reports/release/ci-gate-20261201T142937Z-1796b7'


def load_actual():
    report_bytes = (PROOF / 'release.json').read_bytes()
    observer_bytes = (PROOF / 'observation.json').read_bytes()
    provenance = json.loads((PROOF / 'provenance.json').read_text(encoding='utf-8'))
    return json.loads(report_bytes), json.loads(observer_bytes), provenance, report_bytes, observer_bytes


def repack(report, observer, provenance):
    """Synthetic mutations stay in memory and are never native evidence."""
    raw = json.dumps(report).encode()
    observation = json.dumps(observer).encode()
    provenance = copy.deepcopy(provenance)
    provenance.update(raw_report_sha256=hashlib.sha256(raw).hexdigest(),
                      observer_sha256=hashlib.sha256(observation).hexdigest())
    return report, observer, provenance, raw, observation


class LocalReleaseProof(unittest.TestCase):
    def test_actual_native_red_report_is_verified_but_not_authorized(self):
        result = gate.validate_evidence(*load_actual())
        self.assertEqual((result['passed'], result['failed']), (5, 1))
        self.assertEqual(result['failing_cases'][0]['id'], 'HUM-001')
        self.assertFalse(result['automatic_release_authorized'])

    def test_main_prints_saved_failure_and_remains_red(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(gate.main(), 1)
        self.assertIn('5/6 passed', out.getvalue())
        self.assertIn('HUM-001', out.getvalue())
        self.assertIn('restriction on your account', out.getvalue())
        self.assertIn('saved local release report is red', err.getvalue())

    def test_missing_reference_or_companions_is_closed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gate, 'REFERENCE', Path(folder) / 'release.json'):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(gate.main(), 1)

    def test_raw_or_observer_byte_tampering_is_rejected(self):
        args = list(load_actual())
        for index in [3, 4]:
            changed = list(args)
            changed[index] += b'\n'
            with self.subTest(index=index), self.assertRaises(ValueError):
                gate.validate_evidence(*changed)

    def test_source_pins_preservation_and_trust_cannot_be_substituted(self):
        for key, value in [('eval_commit', '0' * 40), ('stand_commit', '0' * 40),
                           ('l11_commit', '0' * 40), ('judge_digest', '0' * 64),
                           ('archive_sha256', '0' * 64), ('backend', 'cloud'),
                           ('original_preserved', False), ('sources_preserved', False),
                           ('automatic_release_authorized', True)]:
            args = list(load_actual())
            args[2][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                gate.validate_evidence(*args)

    def test_changed_layer_hash_model_or_incomplete_rows_are_rejected(self):
        for key, value in [('gate', 'daily'), ('set_hash', '0' * 12), ('profile', 'clean+D19'),
                           ('judge_model', 'cloud-model'), ('skipped', 1), ('total', 5), ('exit_code', 0)]:
            report, observer, provenance, _, _ = load_actual()
            report[key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                gate.validate_evidence(*repack(report, observer, provenance))

    def test_actual_calls_cannot_claim_all_planned_twenty_five(self):
        report, observer, provenance, _, _ = load_actual()
        observer['ollama_calls_started'] = observer['ollama_calls_succeeded'] = 25
        with self.assertRaises(ValueError):
            gate.validate_evidence(*repack(report, observer, provenance))

    def test_cloud_wrong_endpoint_duplicate_event_or_capture_error_is_rejected(self):
        for mutate in [lambda o: o.update(blocked_cloud_calls=1),
                       lambda o: o.update(endpoint='https://cloud.example'),
                       lambda o: o['events'][0].update(backend='cloud'),
                       lambda o: o['events'][0].update(model='other'),
                       lambda o: o['events'][0].update(case_id='HUM-002'),
                       lambda o: o.update(capture_errors=['write'])]:
            report, observer, provenance, _, _ = load_actual()
            mutate(observer)
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                gate.validate_evidence(*repack(report, observer, provenance))

    def test_even_a_hypothetical_green_report_does_not_authorize_deploy(self):
        report, observer, provenance, _, _ = load_actual()
        for row in report['cases']:
            row['passed'] = True
        report.update(passed=6, failed=0, exit_code=0)
        args = repack(report, observer, provenance)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            (target / 'release.json').write_bytes(args[3])
            (target / 'observation.json').write_bytes(args[4])
            (target / 'provenance.json').write_text(json.dumps(args[2]))
            with mock.patch.object(gate, 'REFERENCE', target / 'release.json'):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(gate.main(), 1)
                self.assertIn('6/6 passed', out.getvalue())
                self.assertIn('not autonomous deployment authorization', err.getvalue())


if __name__ == '__main__':
    unittest.main()
